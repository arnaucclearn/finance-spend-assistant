"""Compares an answer with what its eval case expects. Uses code only, no LLM."""

import re
from decimal import Decimal

from cases import Case

from app.agent.agent import AgentAnswer
from app.answers.figures import find_figures
from app.tools.schemas import ToolResult


def score(case: Case, agent_answer: AgentAnswer) -> list[str]:
    """Return what is wrong with the answer. An empty list means that it passes."""
    answer_type = agent_answer.answer.answer_type
    if answer_type != case.answer_type:
        return [f"Expected {case.answer_type}, got {answer_type}"]
    text = _text(agent_answer)
    figure_failures = _check_figures(case, text)
    text_failures = _check_text(case, text)
    policy_failures = _check_policy(case, agent_answer)
    data_failures = _check_data(case, agent_answer)
    return figure_failures + text_failures + policy_failures + data_failures


def _text(agent_answer: AgentAnswer) -> str:
    answer = agent_answer.answer
    if answer.answer_type == "cannot_answer":
        return answer.reason
    return answer.text_answer


# Text


def _check_figures(case: Case, text: str) -> list[str]:
    failures = []
    for figure in case.figures:
        if not _has_figure(text, figure):
            failures.append(f"Missing figure: {figure}")
    for figure in case.forbidden_figures:
        if _has_figure(text, figure):
            failures.append(f"Forbidden figure: {figure}")
    return failures


def _has_figure(text: str, expected: Decimal) -> bool:
    for figure in find_figures(text):
        if figure.matches(expected):
            return True
    return False


def _check_text(case: Case, text: str) -> list[str]:
    failures = []
    for pattern in case.text_patterns:
        if not _matches(pattern, text):
            failures.append(f"Missing in the text: {pattern}")
    for pattern in case.forbidden_patterns:
        if _matches(pattern, text):
            failures.append(f"Forbidden in the text: {pattern}")
    return failures


def _matches(pattern: str, text: str) -> bool:
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    return match is not None


# Evidence


def _check_policy(case: Case, agent_answer: AgentAnswer) -> list[str]:
    """Check the rule quoted. The verifier has already checked that each quote is in its section."""
    quotes = [citation.quote for citation in agent_answer.answer.policy_citations]
    all_quotes = "\n".join(quotes)
    failures = []
    for pattern in case.quote_patterns:
        if not _matches(pattern, all_quotes):
            failures.append(f"Missing in the policy quotes: {pattern}")
    if case.no_evidence and quotes:
        failures.append("Unexpected policy quotes")
    return failures


def _check_data(case: Case, agent_answer: AgentAnswer) -> list[str]:
    results = _cited_results(agent_answer)
    failures = []
    if case.needs_data and not results:
        failures.append("No tool result cited")
    if case.no_evidence and results:
        failures.append("Unexpected tool results cited")
    if case.invoices is not None and not _has_invoices(results, case.invoices):
        failures.append(f"The evidence is not the {len(case.invoices)} expected invoices")
    return failures


def _cited_results(agent_answer: AgentAnswer) -> list[ToolResult]:
    results = []
    for result_id in agent_answer.answer.result_ids:
        tool_call = agent_answer.tool_calls[result_id]
        results.append(tool_call.result)
    return results


def _has_invoices(results: list[ToolResult], expected: set[str]) -> bool:
    """Whether one of the results, or all of them together, has exactly the expected invoices."""
    all_invoices = set()
    for result in results:
        if result.row_type != "invoice":
            continue
        invoices = {row["invoice_number"] for row in result.rows}
        if invoices == expected:
            return True
        all_invoices.update(invoices)
    return all_invoices == expected and len(expected) > 0
