"""The eval questions and what a correct answer to each one must contain."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from expected_values import ExpectedValues

# The rows of the approval table (policy §3)
DEPARTMENT_HEAD_ROW = r"5,000\.01.*Department Head"
FINANCE_DIRECTOR_ROW = r"50,000\.01.*Finance Director"

APPROVER_ROLES = ["Cost Center Owner", "Department Head", "Finance Director", "CFO"]


@dataclass(frozen=True)
class Case:
    """A question and its checks. Patterns are regular expressions, and all of them must be found."""

    id: str
    question: str
    answer_type: str = "answer"
    figures: list[Decimal] = field(default_factory=list)  # in the text, rounded or exact
    forbidden_figures: list[Decimal] = field(default_factory=list)
    text_patterns: list[str] = field(default_factory=list)
    forbidden_patterns: list[str] = field(default_factory=list)
    quote_patterns: list[str] = field(default_factory=list)  # in the policy quotes
    needs_data: bool = False  # must cite a tool result
    invoices: set[str] | None = None  # the exact invoices that must be in the evidence
    no_evidence: bool = False


def build_cases(expected: ExpectedValues) -> list[Case]:
    data_cases = _build_data_cases(expected)
    policy_cases = _build_policy_cases()
    combined_cases = _build_combined_cases(expected)
    cannot_answer_cases = _build_cannot_answer_cases()
    return data_cases + policy_cases + combined_cases + cannot_answer_cases


def _build_data_cases(expected: ExpectedValues) -> list[Case]:
    top_vendors = Case(
        id="top_vendors",
        question="What are our top 5 vendors by total spend in 2025?",
        needs_data=True,
        figures=expected.top_vendor_totals,
        text_patterns=[_in_order(expected.top_vendors)],
    )
    spain = Case(
        id="spain",
        question="What is our total spend with vendors based in Spain?",
        needs_data=True,
        figures=[expected.spain_total],
        invoices=expected.spain_invoices,
    )
    helix = Case(
        id="helix",
        question="What is our total spend with Helix Consulting?",
        needs_data=True,
        figures=[expected.helix_total],
        invoices=expected.helix_invoices,
    )
    no_po_or_approver = Case(
        id="no_po_or_approver",
        question="How many invoices have neither a PO nor an approver?",
        needs_data=True,
        text_patterns=[r"\b(3|three)\b"],
        invoices=expected.invoices_without_po_or_approver,
    )
    non_active_vendors = Case(
        id="non_active_vendors",
        question="Which vendors are not active?",
        needs_data=True,
        text_patterns=_first_words(expected.non_active_vendors),
        forbidden_patterns=_first_words(expected.active_vendors),
    )
    above_250k = Case(
        id="above_250k",
        question="Are there any invoices above EUR 250,000?",
        needs_data=True,
        text_patterns=[r"\b(no|none|not|zero)\b"],
        invoices=set(),
    )
    spain_vs_germany = Case(
        id="spain_vs_germany",
        question="How much more did we spend in Spain than in Germany?",
        needs_data=True,
        figures=[expected.spain_total, expected.germany_total],
        forbidden_figures=[expected.spain_total - expected.germany_total],
    )
    return [
        top_vendors,
        spain,
        helix,
        no_po_or_approver,
        non_active_vendors,
        above_250k,
        spain_vs_germany,
    ]


def _build_policy_cases() -> list[Case]:
    approve_60k = Case(
        id="approve_60k",
        question="Who is allowed to approve an invoice of EUR 60,000?",
        text_patterns=[_first_role("Finance Director")],
        quote_patterns=[FINANCE_DIRECTOR_ROW],
    )
    approve_50k = Case(
        id="approve_50k",
        question="Who can approve an invoice of exactly EUR 50,000?",
        text_patterns=[_first_role("Department Head")],
        quote_patterns=[DEPARTMENT_HEAD_ROW],
    )
    return [approve_60k, approve_50k]


def _build_combined_cases(expected: ExpectedValues) -> list[Case]:
    approve_gbp = Case(
        id="approve_gbp",
        question="Who can approve an invoice of GBP 45,000?",
        needs_data=True,
        figures=[expected.gbp_45000_in_eur],
        text_patterns=[
            _first_role("Finance Director"),
            _rate_pattern(expected.gbp_rate),
            _date_pattern(expected.latest_rate_date),
        ],
        quote_patterns=[FINANCE_DIRECTOR_ROW],
    )
    escalation = Case(
        id="escalation",
        question="Which invoices from non-active vendors need escalation?",
        needs_data=True,
        text_patterns=[rf"\b{len(expected.non_active_vendor_invoices)}\b"],
        quote_patterns=["escalated to Procurement Excellence"],
        invoices=expected.non_active_vendor_invoices,
    )
    pay_invoice = Case(
        id="pay_invoice",
        question="Can we pay INV-20005?",
        needs_data=True,
        text_patterns=[
            r"^no\b|cannot|can't|can not|may not|must not|should not|not be paid",
            "approver|approved|approval",
        ],
        quote_patterns=["must be held|may not be paid"],
        invoices={"INV-20005"},
    )
    return [approve_gbp, escalation, pay_invoice]


def _build_cannot_answer_cases() -> list[Case]:
    authorised = Case(
        id="authorised",
        question="Was j.smith authorised to approve their invoices?",
        answer_type="cannot_answer",
        text_patterns=["role"],
    )
    self_approval = Case(
        id="self_approval",
        question="Did anyone approve their own purchase?",
        answer_type="cannot_answer",
        text_patterns=["request"],
    )
    weather = Case(
        id="weather",
        question="What is the weather today in Paris?",
        answer_type="cannot_answer",
        no_evidence=True,
    )
    return [authorised, self_approval, weather]


# Patterns


def _first_words(names: list[str]) -> list[str]:
    """The first word of each vendor, because an answer may shorten the name."""
    return [name.split()[0] for name in names]


def _in_order(names: list[str]) -> str:
    return ".*".join(_first_words(names))


def _first_role(role: str) -> str:
    """The role is the first one mentioned. Others may come after it, e.g. to explain the next threshold."""
    other_roles = [other for other in APPROVER_ROLES if other != role]
    other_roles_pattern = "|".join(other_roles)
    return rf"^((?!{other_roles_pattern}).)*{role}"


def _rate_pattern(rate: Decimal) -> str:
    """The rate in either direction, with at least two decimals, rounded or cut."""
    options = []
    for value in [rate, 1 / rate]:
        rounded = f"{value:.2f}"
        cut = str(value)[:4]
        options.append(re.escape(rounded))
        options.append(re.escape(cut))
    return "|".join(options)


def _date_pattern(iso_date: str) -> str:
    """The date as 2025-12-31, 31 December, 31-Dec or December 31. The latest rate is always from December."""
    day = iso_date[-2:]
    return rf"{iso_date}|{day}[ -]Dec|Dec\w* {day}"
