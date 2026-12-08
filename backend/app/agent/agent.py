"""The LLM loop: the model calls tools until it answers, and the verifier checks the answer."""

import json
import logging
from dataclasses import dataclass, field

import anthropic
from anthropic.types import Message, ToolUseBlock
from pydantic import ValidationError

from app.agent.toolbox import Toolbox
from app.answers.schemas import Answer, CannotAnswer, LLMOutput
from app.answers.verifier import Verification, Verifier
from app.tools.schemas import ToolResult

MAX_MODEL_CALLS = 5
MAX_RETRY_CALLS = 1
MAX_TOKENS = 16000
EFFORT = "medium"

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """The LLM provider failed."""


class LLMTimeoutError(LLMError):
    """The LLM took too long."""


class NoVerifiedAnswerError(Exception):
    """The LLM did not produce an answer that passes the checks."""


class InvalidAnswerError(Exception):
    """An answer failed the hard checks. The message tells the LLM why."""


@dataclass(frozen=True)
class ToolCall:
    """A successful tool call."""

    tool: str
    arguments: dict
    result: ToolResult


@dataclass(frozen=True)
class AgentAnswer:
    """A verified answer. `tool_calls` holds every successful call of the request, by result ID."""

    answer: Answer | CannotAnswer
    tool_calls: dict[str, ToolCall]
    warnings: list[str]
    retries: int


@dataclass
class Request:
    """The state of one question: the conversation with the LLM and its tool calls."""

    question: str
    messages: list[dict] = field(default_factory=list)
    tool_calls: dict[str, ToolCall] = field(default_factory=dict)


class Agent:
    def __init__(
        self, client: anthropic.Anthropic, model: str, system_prompt: str, toolbox: Toolbox, verifier: Verifier
    ):
        self._client = client
        self._model = model
        self._system_prompt = system_prompt
        self._toolbox = toolbox
        self._verifier = verifier

    def ask(self, question: str) -> AgentAnswer:
        """Answer a question. Raise LLMError or NoVerifiedAnswerError if it is not possible."""
        request = Request(question)
        try:
            agent_answer = self._answer(request)
        except (LLMError, NoVerifiedAnswerError) as error:
            self._log_failure(request, error)
            raise
        self._log_answer(request, agent_answer)
        return agent_answer

    def _answer(self, request: Request) -> AgentAnswer:
        """Get an answer from the LLM and check it, with one retry."""
        self._add_user_message(request, request.question)
        answer_json = self._run_loop(request, MAX_MODEL_CALLS)
        try:
            agent_answer = self._check_answer(request, answer_json, retries=0)
        except InvalidAnswerError as error:
            agent_answer = self._retry(request, error)
        return agent_answer

    def _retry(self, request: Request, error: InvalidAnswerError) -> AgentAnswer:
        """Tell the LLM what was wrong and give it one more chance."""
        logger.warning("Answer rejected: %s", error)
        self._add_user_message(request, f"Your answer was rejected:\n{error}\nFix it and answer again.")
        answer_json = self._run_loop(request, MAX_RETRY_CALLS)
        try:
            agent_answer = self._check_answer(request, answer_json, retries=1)
        except InvalidAnswerError as second_error:
            raise NoVerifiedAnswerError(f"Rejected twice: {second_error}") from second_error
        return agent_answer

    # Loop

    def _run_loop(self, request: Request, max_calls: int) -> str:
        """Call the model, running the tools it asks for, until it writes its final answer. Return it as JSON."""
        for _ in range(max_calls):
            response = self._call_model(request.messages)
            request.messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "end_turn":
                return self._final_text(response)
            if response.stop_reason != "tool_use":
                raise NoVerifiedAnswerError(f"The LLM stopped early: {response.stop_reason}")
            tool_results = self._run_tools(request, response)
            request.messages.append({"role": "user", "content": tool_results})
        raise NoVerifiedAnswerError(f"No final answer after {max_calls} model calls")

    def _call_model(self, messages: list[dict]) -> Message:
        # The cache covers the tools and the system prompt, which are the same for every question
        system = [{"type": "text", "text": self._system_prompt, "cache_control": {"type": "ephemeral"}}]
        output_config = {"effort": EFFORT, "format": self._answer_format()}
        tools = self._toolbox.definitions()
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=MAX_TOKENS,
                system=system,
                tools=tools,
                output_config=output_config,
                messages=messages,
            )
        except anthropic.APITimeoutError as error:
            raise LLMTimeoutError("The LLM took too long") from error
        except anthropic.APIError as error:
            raise LLMError(f"The LLM provider failed: {error}") from error
        return response

    def _answer_format(self) -> dict:
        """The JSON schema that the final answer must follow."""
        schema = anthropic.transform_schema(LLMOutput)
        answer_format = {"type": "json_schema", "schema": schema}
        return answer_format

    def _final_text(self, response: Message) -> str:
        texts = [block.text for block in response.content if block.type == "text"]
        if not texts:
            return ""
        return texts[-1]

    def _add_user_message(self, request: Request, text: str) -> None:
        message = {"role": "user", "content": text}
        request.messages.append(message)

    # Tools

    def _run_tools(self, request: Request, response: Message) -> list[dict]:
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                tool_result = self._run_tool(request, block)
                tool_results.append(tool_result)
        return tool_results

    def _run_tool(self, request: Request, block: ToolUseBlock) -> dict:
        """Run one tool. If its arguments are not valid, return the error so that the LLM can fix them."""
        try:
            result = self._toolbox.run(block.name, block.input)
        except ValueError as error:
            logger.warning("Tool call rejected: %s %s: %s", block.name, block.input, error)
            return {"type": "tool_result", "tool_use_id": block.id, "content": str(error), "is_error": True}
        result_id = f"r{len(request.tool_calls) + 1}"
        request.tool_calls[result_id] = ToolCall(block.name, block.input, result)
        content = self._result_for_llm(result_id, result)
        return {"type": "tool_result", "tool_use_id": block.id, "content": content}

    def _result_for_llm(self, result_id: str, result: ToolResult) -> str:
        content = {
            "result_id": result_id,
            "summary": result.summary,
            "notes": result.notes,
        }
        if result.llm_rows:
            content["rows"] = result.llm_rows
        content_json = json.dumps(content)
        return content_json

    # Checks

    def _check_answer(self, request: Request, answer_json: str, retries: int) -> AgentAnswer:
        """Return the answer if it passes the hard checks, or raise InvalidAnswerError."""
        answer = self._parse_answer(answer_json)
        verification = self._verify(request, answer)
        if verification.errors:
            error_list = "\n".join(verification.errors)
            raise InvalidAnswerError(error_list)
        agent_answer = AgentAnswer(answer, request.tool_calls, verification.warnings, retries)
        return agent_answer

    def _parse_answer(self, answer_json: str) -> Answer | CannotAnswer:
        try:
            output = LLMOutput.model_validate_json(answer_json)
        except ValidationError as error:
            raise InvalidAnswerError(str(error)) from error
        return output.answer

    def _verify(self, request: Request, answer: Answer | CannotAnswer) -> Verification:
        results = {}
        for result_id, tool_call in request.tool_calls.items():
            results[result_id] = tool_call.result
        verification = self._verifier.verify(answer, results, request.question)
        return verification

    # Logging

    def _log_answer(self, request: Request, agent_answer: AgentAnswer) -> None:
        record = self._log_record(request)
        record["answer"] = agent_answer.answer.model_dump()
        record["warnings"] = agent_answer.warnings
        record["retries"] = agent_answer.retries
        record_json = json.dumps(record, ensure_ascii=False)
        logger.info(record_json)

    def _log_failure(self, request: Request, error: Exception) -> None:
        record = self._log_record(request)
        record["error"] = f"{type(error).__name__}: {error}"
        record_json = json.dumps(record, ensure_ascii=False)
        logger.error(record_json)

    def _log_record(self, request: Request) -> dict:
        """What is logged for every question."""
        tool_calls = {}
        for result_id, tool_call in request.tool_calls.items():
            tool_calls[result_id] = {"tool": tool_call.tool, "arguments": tool_call.arguments}
        record = {"question": request.question, "model": self._model, "tool_calls": tool_calls}
        return record
