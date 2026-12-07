"""Deterministic checks on the LLM's answer.

Hard checks find errors, which mean the answer must not be shown: an unknown result ID or an invented quote.
Soft checks find warnings, shown with the answer: a figure, invoice number or policy section
that is not in the evidence it cites.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.answers.figures import Figure, find_figures
from app.answers.schemas import Answer, CannotAnswer
from app.policy import Policy
from app.tools.schemas import ToolResult

INVOICE_NUMBER = re.compile(r"\bINV-\d+\b")
POLICY_SECTION = re.compile(r"§\d+(?:\.\d+)?")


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
        invoice_warnings = self._find_invoice_warnings(text, cited_results, question)
        section_warnings = self._find_section_warnings(text, answer, question)
        return figure_warnings + invoice_warnings + section_warnings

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

    # Invoice numbers

    def _find_invoice_warnings(self, text: str, cited_results: list[ToolResult], question: str) -> list[str]:
        known_values = set()
        for result in cited_results:
            known_values.update(self._result_values(result))
        warnings = []
        invoice_numbers = set(INVOICE_NUMBER.findall(text))
        for invoice_number in sorted(invoice_numbers):
            is_known = invoice_number in known_values or invoice_number in question
            if not is_known:
                warnings.append(f"The invoice {invoice_number} is not in the evidence")
        return warnings

    # Policy sections

    def _find_section_warnings(self, text: str, answer: Answer | CannotAnswer, question: str) -> list[str]:
        warnings = []
        sections = set(POLICY_SECTION.findall(text))
        for section in sorted(sections):
            is_known = self._is_cited(section, answer) or section in question
            if not is_known:
                warnings.append(f"The section {section} is not in the evidence")
        return warnings

    def _is_cited(self, section: str, answer: Answer | CannotAnswer) -> bool:
        """Whether the answer cites the section, a section that contains it, or one of its subsections."""
        for citation in answer.policy_citations:
            is_same = section == citation.section
            is_inside = section.startswith(f"{citation.section}.")
            contains_it = citation.section.startswith(f"{section}.")
            if is_same or is_inside or contains_it:
                return True
        return False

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
