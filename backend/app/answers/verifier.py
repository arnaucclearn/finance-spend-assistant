"""Deterministic checks on the LLM's answer.

Hard checks find errors, which mean the answer must not be shown: an unknown result ID or an invented quote.
Soft checks find warnings, shown with the answer: a figure or name that is not in the evidence it cites.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import get_args

from app.answers.figures import Figure, find_figures
from app.answers.schemas import Answer, CannotAnswer
from app.policy import Policy
from app.tools.schemas import Approver, ToolResult, Vendor

INVOICE_NUMBER = re.compile(r"\bINV-\d+\b")
KNOWN_NAMES = get_args(Vendor) + get_args(Approver)


@dataclass(frozen=True)
class Verification:
    errors: list[str]
    warnings: list[str]


class Verifier:
    """Checks answers against the policy and the tool results they cite."""

    def __init__(self, policy: Policy):
        self._policy = policy

    def verify(self, answer: Answer | CannotAnswer, results: dict[str, ToolResult], question: str) -> Verification:
        """Check an answer. `results` holds every tool result of the request, by ID."""
        errors = self._find_errors(answer, results)
        if errors:
            return Verification(errors=errors, warnings=[])
        warnings = self._find_warnings(answer, results, question)
        return Verification(errors=[], warnings=warnings)

    # Hard checks

    def _find_errors(self, answer: Answer | CannotAnswer, results: dict[str, ToolResult]) -> list[str]:
        id_errors = self._find_id_errors(answer, results)
        quote_errors = self._find_quote_errors(answer)
        return id_errors + quote_errors

    def _find_id_errors(self, answer: Answer | CannotAnswer, results: dict[str, ToolResult]) -> list[str]:
        errors = []
        for result_id in answer.result_ids:
            if result_id not in results:
                errors.append(f"Result {result_id} does not exist")
        return errors

    def _find_quote_errors(self, answer: Answer | CannotAnswer) -> list[str]:
        errors = []
        for citation in answer.policy_citations:
            if not self._policy.has_section(citation.section):
                errors.append(f"Section {citation.section} does not exist in the policy")
                continue
            if not self._policy.contains_quote(citation.section, citation.quote):
                errors.append(f'Quote not found in {citation.section}: "{citation.quote}"')
        return errors

    # Soft checks

    def _find_warnings(
        self, answer: Answer | CannotAnswer, results: dict[str, ToolResult], question: str
    ) -> list[str]:
        text = self._answer_text(answer)
        cited_results = []
        for result_id in answer.result_ids:
            cited_results.append(results[result_id])
        figure_warnings = self._find_figure_warnings(text, answer, cited_results, question)
        name_warnings = self._find_name_warnings(text, cited_results, question)
        return figure_warnings + name_warnings

    def _answer_text(self, answer: Answer | CannotAnswer) -> str:
        if isinstance(answer, CannotAnswer):
            return answer.reason
        return answer.text_answer

    # Figures

    def _find_figure_warnings(
        self, text: str, answer: Answer | CannotAnswer, cited_results: list[ToolResult], question: str
    ) -> list[str]:
        sources = self._result_numbers(cited_results)
        sources += self._text_numbers(question)
        for citation in answer.policy_citations:
            section_text = self._policy.section_text(citation.section)
            sources += self._text_numbers(section_text)
        warnings = []
        for figure in find_figures(text):
            warning = f"The figure {figure.text} is not in the evidence"
            if not self._is_in_sources(figure, sources) and warning not in warnings:
                warnings.append(warning)
        return warnings

    def _is_in_sources(self, figure: Figure, sources: list[Decimal]) -> bool:
        return any(figure.matches(source) for source in sources)

    def _result_numbers(self, results: list[ToolResult]) -> list[Decimal]:
        numbers = []
        for result in results:
            for value in self._result_values(result):
                numbers += self._value_numbers(value)
            for note in result.notes:
                numbers += self._text_numbers(note)
        return numbers

    def _value_numbers(self, value: object) -> list[Decimal]:
        if isinstance(value, int | float):
            return [Decimal(str(value))]
        return []

    def _text_numbers(self, text: str) -> list[Decimal]:
        numbers = []
        for figure in find_figures(text):
            numbers.append(figure.value)
        return numbers

    # Names

    def _find_name_warnings(self, text: str, cited_results: list[ToolResult], question: str) -> list[str]:
        """Check the invoice numbers, vendors and approvers mentioned in the text."""
        known_values = set()
        for result in cited_results:
            known_values.update(self._result_values(result))
        warnings = []
        for name in self._find_names(text):
            is_known = name in known_values or name in question
            if not is_known:
                warnings.append(f"{name} is not in the evidence")
        return warnings

    def _find_names(self, text: str) -> list[str]:
        invoice_numbers = set(INVOICE_NUMBER.findall(text))
        names = sorted(invoice_numbers)
        for name in KNOWN_NAMES:
            if name in text:
                names.append(name)
        return names

    # Results

    def _result_values(self, result: ToolResult) -> list:
        """Return every value in the summary and rows of a result."""
        return self._leaf_values([result.summary, result.rows])

    def _leaf_values(self, value: object) -> list:
        if isinstance(value, dict):
            children = list(value.values())
            return self._leaf_values(children)
        if not isinstance(value, list):
            return [value]
        leaves = []
        for child in value:
            leaves += self._leaf_values(child)
        return leaves
