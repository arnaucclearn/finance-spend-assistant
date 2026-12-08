"""Asks the eval questions to the real LLM, which costs money, and reports the results.

Usage, from the root of the repo:
    PYTHONPATH=backend uv run --project backend python evals/run_evals.py --label baseline --runs 3
"""

import argparse
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import anthropic
from cases import Case, build_cases
from dotenv import load_dotenv
from expected_values import calculate_expected_values
from scoring import score

from app.agent.agent import Agent, AgentAnswer, LLMError, NoVerifiedAnswerError
from app.agent.prompt import build_system_prompt
from app.agent.toolbox import Toolbox
from app.answers.verifier import Verifier
from app.main import DATA_DIR, converter, finance_data
from app.policy import load_policy

EVALS_DIR = Path(__file__).parent
RESULTS_DIR = EVALS_DIR / "results"
ENV_PATH = EVALS_DIR.parent / "backend" / ".env"
TIMEOUT_SECONDS = 60

# Outcome of an answer, and its meaning
OUTCOMES = {
    "correct": "Passes",
    "correct_with_warning": "Passes, but the analyst sees a warning",
    "wrong_with_warning": "Fails, but the analyst sees a warning",
    "wrong_no_warning": "Fails, and the analyst sees no warning",
    "wrongly_abstained": "Could have been answered",
    "error": "No answer",
}

# USD per million tokens: input, cache write, cache read, output
PRICES = {
    "claude-opus-5-5": (4, 5, 0.2, 20),
    "claude-sonnet-5-5": (2, 2.5, 0.1, 10),
    "claude-haiku-5-5": (0.1, 0.125, 0.01, 0.5),
}


@dataclass
class Result:
    """One answer to one question."""

    case_id: str
    question: str
    expected_type: str
    run: int
    outcome: str = "error"
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    retries: int = 0
    model_calls: int = 0
    tool_calls: list[str] = field(default_factory=list)
    repeated_queries: int = 0
    seconds: float = 0
    cost_usd: float = 0
    answer: dict | None = None


class RecordingClient:
    """Wraps the Anthropic client to keep the responses, which have the cost and the tool calls."""

    def __init__(self, client: anthropic.Anthropic):
        self.messages = self
        self.responses = []
        self._client = client

    def create(self, **arguments):
        response = self._client.messages.create(**arguments)
        self.responses.append(response)
        return response


def main() -> None:
    arguments = _parse_arguments()
    load_dotenv(ENV_PATH)
    client = RecordingClient(anthropic.Anthropic(timeout=TIMEOUT_SECONDS))
    agent = _create_agent(client, arguments.model)
    expected = calculate_expected_values()
    cases = build_cases(expected)
    results = []
    for run in range(1, arguments.runs + 1):
        for case in cases:
            result = _run_case(case, run, agent, client, arguments.model)
            results.append(result)
            _save(results, arguments)
            _print_progress(result)
    _print_report(cases, results)


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True, help="Name of the results file")
    parser.add_argument("--runs", type=int, default=1, help="Times that each question is asked")
    parser.add_argument("--model", choices=list(PRICES), default="claude-opus-5-5")
    return parser.parse_args()


# Running


def _create_agent(client: RecordingClient, model: str) -> Agent:
    policy = load_policy(DATA_DIR / "procurement_policy.md")
    system_prompt = build_system_prompt(policy.text)
    toolbox = Toolbox(finance_data, converter)
    verifier = Verifier(policy)
    agent = Agent(client, model, system_prompt, toolbox, verifier)
    return agent


def _run_case(case: Case, run: int, agent: Agent, client: RecordingClient, model: str) -> Result:
    result = Result(case.id, case.question, case.answer_type, run)
    client.responses.clear()
    start = time.perf_counter()
    try:
        agent_answer = agent.ask(case.question)
    except (LLMError, NoVerifiedAnswerError) as error:
        result.failures = [f"{type(error).__name__}: {error}"]
    else:
        _add_answer(result, case, agent_answer)
    seconds = time.perf_counter() - start
    result.seconds = round(seconds, 1)
    _add_usage(result, client.responses, model)
    return result


def _add_answer(result: Result, case: Case, agent_answer: AgentAnswer) -> None:
    result.failures = score(case, agent_answer)
    result.warnings = agent_answer.warnings
    result.retries = agent_answer.retries
    result.answer = agent_answer.answer.model_dump()
    result.outcome = _outcome(case, result)


def _outcome(case: Case, result: Result) -> str:
    passed = len(result.failures) == 0
    has_warning = len(result.warnings) > 0
    abstained = result.answer["answer_type"] == "cannot_answer"
    if passed and has_warning:
        return "correct_with_warning"
    if passed:
        return "correct"
    if abstained and case.answer_type == "answer":
        return "wrongly_abstained"
    if has_warning:
        return "wrong_with_warning"
    return "wrong_no_warning"


def _add_usage(result: Result, responses: list, model: str) -> None:
    result.model_calls = len(responses)
    for response in responses:
        result.tool_calls += _tool_calls(response)
        result.cost_usd += _cost(response.usage, model)
    unique_calls = set(result.tool_calls)
    result.repeated_queries = len(result.tool_calls) - len(unique_calls)


def _tool_calls(response: anthropic.types.Message) -> list[str]:
    tool_calls = []
    for block in response.content:
        if block.type == "tool_use":
            arguments = json.dumps(block.input, sort_keys=True)
            tool_calls.append(f"{block.name} {arguments}")
    return tool_calls


def _cost(usage: anthropic.types.Usage, model: str) -> float:
    input_price, write_price, read_price, output_price = PRICES[model]
    cost = usage.input_tokens * input_price
    cost += (usage.cache_creation_input_tokens or 0) * write_price
    cost += (usage.cache_read_input_tokens or 0) * read_price
    cost += usage.output_tokens * output_price
    return cost / 1_000_000


# Reporting


def _save(results: list[Result], arguments: argparse.Namespace) -> None:
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{arguments.label}.json"
    content = {"model": arguments.model, "results": [asdict(result) for result in results]}
    content_json = json.dumps(content, indent=2, ensure_ascii=False)
    path.write_text(content_json + "\n", encoding="utf-8")


def _print_progress(result: Result) -> None:
    status = "FAIL" if result.failures else "ok"
    print(f"{status:4} {result.case_id} (run {result.run})", flush=True)


def _print_report(cases: list[Case], results: list[Result]) -> None:
    columns = ["passed", "calls", "repeated", "warnings", "retries", "seconds", "slowest", "USD"]
    header = "".join(f"{column:>10}" for column in columns)
    print(f"\n{'':20}{header}")
    for case in cases:
        case_results = [result for result in results if result.case_id == case.id]
        _print_row(case.id, case_results)
    _print_row("TOTAL", results)
    print("\nPassed, repeated, warnings, retries and USD are totals. Calls and seconds are averages per answer.\n")
    _print_outcomes(results)
    _print_abstentions(results)
    for result in results:
        _print_details(result)


def _print_outcomes(results: list[Result]) -> None:
    for outcome, meaning in OUTCOMES.items():
        count = sum(1 for result in results if result.outcome == outcome)
        print(f"{outcome:22}{count:>4}   {meaning}")
    print()


def _print_abstentions(results: list[Result]) -> None:
    """Whether the agent chose to answer or to abstain, right or wrong. Errors are left out."""
    print(f"{'':16}{'answered':>10}{'abstained':>12}")
    _print_abstention_row("should answer", "answer", results)
    _print_abstention_row("should abstain", "cannot_answer", results)
    print()


def _print_abstention_row(name: str, expected_type: str, results: list[Result]) -> None:
    answered = 0
    abstained = 0
    for result in results:
        if result.answer is None or result.expected_type != expected_type:
            continue
        if result.answer["answer_type"] == "answer":
            answered += 1
        else:
            abstained += 1
    print(f"{name:16}{answered:>10}{abstained:>12}")


def _print_row(name: str, results: list[Result]) -> None:
    count = len(results)
    passed = sum(1 for result in results if not result.failures)
    calls = sum(result.model_calls for result in results) / count
    repeated = sum(result.repeated_queries for result in results)
    warnings = sum(len(result.warnings) for result in results)
    retries = sum(result.retries for result in results)
    seconds = sum(result.seconds for result in results) / count
    slowest = max(result.seconds for result in results)
    cost = sum(result.cost_usd for result in results)
    values = [
        f"{passed}/{count}",
        f"{calls:.1f}",
        repeated,
        warnings,
        retries,
        f"{seconds:.1f}",
        f"{slowest:.1f}",
        f"{cost:.4f}",
    ]
    row = "".join(f"{value:>10}" for value in values)
    print(f"{name:20}{row}")


def _print_details(result: Result) -> None:
    for failure in result.failures:
        print(f"FAIL {result.case_id} (run {result.run}): {failure}")
    for warning in result.warnings:
        print(f"warning {result.case_id} (run {result.run}): {warning}")


if __name__ == "__main__":
    main()
