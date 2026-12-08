"""Tests of the LLM loop with a fake LLM that replies with prepared responses."""

import json
import logging
from functools import partial
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.agent.agent import Agent, LLMError, LLMTimeoutError, NoVerifiedAnswerError
from app.agent.prompt import build_system_prompt
from app.agent.toolbox import Toolbox
from app.answers.verifier import Verifier

QUESTION = "What is our total spend with vendors based in Spain?"
API_REQUEST = httpx2.Request("POST", "https://api.anthropic.com")


class FakeClient:
    """Replaces the Anthropic client. Returns the responses in order and records the messages of each call."""

    def __init__(self, responses):
        self.messages = self
        self.calls = []
        self._responses = list(responses)

    def create(self, **arguments):
        messages = list(arguments["messages"])
        self.calls.append(messages)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def toolbox(finance_data, ecb_converter):
    toolbox = Toolbox(finance_data, ecb_converter)
    return toolbox


@pytest.fixture
def make_agent(policy, toolbox):
    """Creates an agent and its fake client from the prepared responses."""
    make_agent = partial(_make_agent, policy, toolbox)
    return make_agent


def _make_agent(policy, toolbox, *responses):
    client = FakeClient(responses)
    system_prompt = build_system_prompt(policy.text)
    verifier = Verifier(policy)
    agent = Agent(client, "fake-model", system_prompt, toolbox, verifier)
    return agent, client


def _tool_use(name, arguments, block_id="t1"):
    block = SimpleNamespace(type="tool_use", id=block_id, name=name, input=arguments)
    return block


def _tool_response(*blocks):
    response = SimpleNamespace(stop_reason="tool_use", content=list(blocks))
    return response


def _answer_response(text, result_ids=(), citations=()):
    answer = {
        "answer_type": "answer",
        "result_ids": list(result_ids),
        "policy_citations": list(citations),
        "text_answer": text,
    }
    output_json = json.dumps({"answer": answer})
    block = SimpleNamespace(type="text", text=output_json)
    response = SimpleNamespace(stop_reason="end_turn", content=[block])
    return response


SPAIN_CALL = _tool_response(_tool_use("query_spend", {"country": ["Spain"]}))
SPAIN_ANSWER = _answer_response("We spent EUR 2,631,938.81.", ["r1"])
BAD_QUOTE = {"section": "§3", "quote": "The CEO approves every invoice"}
BAD_QUOTE_ANSWER = _answer_response("The CEO.", citations=[BAD_QUOTE])


# Answers


def test_answers_with_a_tool_result(make_agent):
    agent, _ = make_agent(SPAIN_CALL, SPAIN_ANSWER)

    agent_answer = agent.ask(QUESTION)

    assert agent_answer.answer.text_answer == "We spent EUR 2,631,938.81."
    assert agent_answer.warnings == []
    assert agent_answer.retries == 0
    tool_call = agent_answer.tool_calls["r1"]
    assert tool_call.tool == "query_spend"
    assert tool_call.arguments == {"country": ["Spain"]}
    assert len(tool_call.result.rows) == 49


def test_sends_the_result_to_the_llm_without_the_evidence_rows(make_agent):
    agent, client = make_agent(SPAIN_CALL, SPAIN_ANSWER)

    agent.ask(QUESTION)

    tool_result = client.calls[1][-1]["content"][0]
    content = json.loads(tool_result["content"])
    assert tool_result["tool_use_id"] == "t1"
    assert content["result_id"] == "r1"
    assert content["summary"]["total_eur"] == 2631938.81
    assert "rows" not in content


def test_runs_several_tools_in_one_turn(make_agent):
    spain = _tool_use("query_spend", {"country": ["Spain"]}, "t1")
    germany = _tool_use("query_spend", {"country": ["Germany"]}, "t2")
    answer = _answer_response("EUR 2,631,938.81 and EUR 753,471.70.", ["r1", "r2"])
    agent, client = make_agent(_tool_response(spain, germany), answer)

    agent_answer = agent.ask("Compare Spain and Germany")

    assert list(agent_answer.tool_calls) == ["r1", "r2"]
    assert len(client.calls[1][-1]["content"]) == 2
    assert agent_answer.warnings == []


def test_warnings_do_not_stop_the_answer(make_agent):
    agent, _ = make_agent(SPAIN_CALL, _answer_response("We spent EUR 1.", ["r1"]))

    agent_answer = agent.ask(QUESTION)

    assert agent_answer.warnings == ["The figure 1 is not in the evidence"]
    assert agent_answer.retries == 0


def test_result_ids_start_again_with_each_question(make_agent):
    agent, _ = make_agent(SPAIN_CALL, SPAIN_ANSWER, SPAIN_CALL, SPAIN_ANSWER)

    agent.ask(QUESTION)
    agent_answer = agent.ask(QUESTION)

    assert list(agent_answer.tool_calls) == ["r1"]


def test_logs_the_request(make_agent, caplog):
    agent, _ = make_agent(SPAIN_CALL, SPAIN_ANSWER)

    with caplog.at_level(logging.INFO):
        agent.ask(QUESTION)

    record = json.loads(caplog.messages[-1])
    assert record["question"] == QUESTION
    assert record["tool_calls"] == {"r1": {"tool": "query_spend", "arguments": {"country": ["Spain"]}}}
    assert record["answer"]["result_ids"] == ["r1"]


def test_logs_a_failed_request(make_agent, caplog):
    agent, _ = make_agent(SPAIN_CALL, anthropic.APITimeoutError(request=API_REQUEST))

    with pytest.raises(LLMTimeoutError):
        agent.ask(QUESTION)

    record = json.loads(caplog.messages[-1])
    assert record == {
        "question": QUESTION,
        "model": "fake-model",
        "tool_calls": {"r1": {"tool": "query_spend", "arguments": {"country": ["Spain"]}}},
        "error": "LLMTimeoutError: The LLM took too long",
    }


# Invalid tool calls


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("query_spend", {"country": ["Atlantis"]}),
        ("convert_currency", {"amount": 1, "from_currency": "XYZ", "to_currency": "EUR"}),
        ("delete_invoices", {}),
    ],
)
def test_invalid_tool_calls_go_back_to_the_llm(make_agent, name, arguments):
    bad_call = _tool_response(_tool_use(name, arguments))
    agent, client = make_agent(bad_call, SPAIN_CALL, SPAIN_ANSWER)

    agent_answer = agent.ask(QUESTION)

    tool_result = client.calls[1][-1]["content"][0]
    assert tool_result["is_error"]
    assert list(agent_answer.tool_calls) == ["r1"]


# Retry


def test_retries_once_with_the_reason(make_agent):
    agent, client = make_agent(SPAIN_CALL, BAD_QUOTE_ANSWER, SPAIN_ANSWER)

    agent_answer = agent.ask(QUESTION)

    retry_message = client.calls[2][-1]["content"]
    assert 'Quote not found in §3: "The CEO approves every invoice"' in retry_message
    assert agent_answer.answer.text_answer == "We spent EUR 2,631,938.81."
    assert agent_answer.retries == 1


def test_retries_an_answer_that_breaks_the_schema(make_agent):
    no_evidence = _answer_response("We spent a lot.")
    agent, client = make_agent(SPAIN_CALL, no_evidence, SPAIN_ANSWER)

    agent_answer = agent.ask(QUESTION)

    retry_message = client.calls[2][-1]["content"]
    assert "at least one tool result or policy section" in retry_message
    assert agent_answer.retries == 1


def test_fails_after_the_second_rejection(make_agent):
    agent, client = make_agent(BAD_QUOTE_ANSWER, BAD_QUOTE_ANSWER)

    with pytest.raises(NoVerifiedAnswerError, match="Rejected twice"):
        agent.ask(QUESTION)

    assert len(client.calls) == 2


# Failures


def test_stops_after_5_model_calls(make_agent):
    agent, client = make_agent(*[SPAIN_CALL] * 10)

    with pytest.raises(NoVerifiedAnswerError, match="5 model calls"):
        agent.ask(QUESTION)

    assert len(client.calls) == 5


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_stopping_early_is_an_error(make_agent, stop_reason):
    agent, _ = make_agent(SimpleNamespace(stop_reason=stop_reason, content=[]))

    with pytest.raises(NoVerifiedAnswerError, match=stop_reason):
        agent.ask(QUESTION)


def test_timeout(make_agent):
    agent, _ = make_agent(anthropic.APITimeoutError(request=API_REQUEST))

    with pytest.raises(LLMTimeoutError):
        agent.ask(QUESTION)


def test_provider_error(make_agent):
    agent, _ = make_agent(anthropic.APIConnectionError(request=API_REQUEST))

    with pytest.raises(LLMError):
        agent.ask(QUESTION)


# Prompt


def test_system_prompt_contains_the_whole_policy(policy):
    system_prompt = build_system_prompt(policy.text)

    assert policy.text in system_prompt


def test_tool_definitions(toolbox):
    definitions = toolbox.definitions()

    names = [definition["name"] for definition in definitions]
    assert names == ["query_spend", "find_invoices", "list_vendors", "convert_currency"]
    assert "Spain" in json.dumps(definitions[0]["input_schema"])
