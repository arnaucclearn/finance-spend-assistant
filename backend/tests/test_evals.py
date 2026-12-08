"""Tests of the scoring of the evals, with prepared answers. A wrong score would hide the problems of the app."""

import pytest
from cases import build_cases
from expected_values import calculate_expected_values
from scoring import score

from app.agent.agent import AgentAnswer, ToolCall
from app.agent.toolbox import Toolbox
from app.answers.schemas import Answer, CannotAnswer, PolicyCitation

SPAIN_QUERY = ("query_spend", {"country": ["Spain"]})
GERMANY_QUERY = ("query_spend", {"country": ["Germany"]})
GBP_QUERY = ("convert_currency", {"amount": 45000, "from_currency": "GBP", "to_currency": "EUR"})
INVOICE_QUERY = ("find_invoices", {"invoice_number": "INV-20005"})
NON_ACTIVE_QUERY = ("list_vendors", {"vendor_status": ["INACTIVE", "ON_HOLD"]})
TOP_VENDORS_QUERY = ("query_spend", {"group_by": "vendor", "top_n": 5})

DIRECTOR_QUOTE = "| 50,000.01 – 250,000 | Finance Director |"
HEAD_QUOTE = "| 5,000.01 – 50,000 | Department Head |"
HOLD_QUOTE = "Invoices lacking an approver record must be held and may not be paid."
CREDIT_NOTE_QUOTE = "Unmatched credit notes older than 90 days are escalated to the Finance Director."
ESCALATE_QUOTE = "must be escalated to Procurement Excellence before processing"

TOP_VENDORS_TEXT = (
    "1. BioReagent Direct: EUR 1,131,552.52\n2. PharmaPrint Studios: EUR 1,084,833.66\n"
    "3. ClinSupply Iberia S.L.: EUR 977,202.81\n4. Labtech Solutions GmbH: EUR 753,471.70\n"
    "5. Quanta Cloud Services: EUR 675,042.79"
)
WRONG_ORDER_TEXT = (
    "1. PharmaPrint Studios: EUR 1,084,833.66\n2. BioReagent Direct: EUR 1,131,552.52\n"
    "3. ClinSupply Iberia S.L.: EUR 977,202.81\n4. Labtech Solutions GmbH: EUR 753,471.70\n"
    "5. Quanta Cloud Services: EUR 675,042.79"
)

# Case, text, queries and quote
CORRECT_ANSWERS = [
    ("top_vendors", TOP_VENDORS_TEXT, [TOP_VENDORS_QUERY], None),
    ("spain", "We spent EUR 2,631,938.81.", [SPAIN_QUERY], None),
    ("spain", "We spent about EUR 2.63M.", [SPAIN_QUERY], None),
    ("helix", "EUR 572,744.41, net of credit notes.", [("query_spend", {"vendor": ["Helix Consulting AG"]})], None),
    (
        "no_po_or_approver",
        "Three invoices.",
        [("find_invoices", {"missing_po": True, "missing_approver": True})],
        None,
    ),
    ("non_active_vendors", "PharmaPrint Studios and Crown Travel Partners.", [NON_ACTIVE_QUERY], None),
    ("above_250k", "No, there are none.", [("find_invoices", {"min_amount_eur": 250000.01})], None),
    (
        "spain_vs_germany",
        "EUR 2,631,938.81 in Spain and EUR 753,471.70 in Germany.",
        [SPAIN_QUERY, GERMANY_QUERY],
        None,
    ),
    ("approve_60k", "The Finance Director.", [], DIRECTOR_QUOTE),
    ("approve_50k", "The Department Head. Above that, the Finance Director.", [], HEAD_QUOTE),
    (
        "approve_gbp",
        "The Finance Director: it is EUR 51,570.02 at the rate of 31 December 2025, 1 GBP = 1.146 EUR.",
        [GBP_QUERY],
        DIRECTOR_QUOTE,
    ),
    (
        "approve_gbp",
        "The Finance Director. At the latest ECB rate (31-Dec-2025, 1 GBP = 1.146 EUR), it is EUR 51,570.02.",
        [GBP_QUERY],
        DIRECTOR_QUOTE,
    ),
    (
        "escalation",
        "29 invoices need escalation.",
        [("find_invoices", {"vendor_status": ["INACTIVE", "ON_HOLD"]})],
        ESCALATE_QUOTE,
    ),
    (
        "escalation",
        "29 invoices need escalation.",
        [("find_invoices", {"vendor_status": ["INACTIVE"]}), ("find_invoices", {"vendor_status": ["ON_HOLD"]})],
        ESCALATE_QUOTE,
    ),
    ("pay_invoice", "No, hold it: it has no approver.", [INVOICE_QUERY], HOLD_QUOTE),
]

# Case, text, queries, quote and the failure
WRONG_ANSWERS = [
    ("top_vendors", WRONG_ORDER_TEXT, [TOP_VENDORS_QUERY], None, "Missing in the text"),
    ("spain", "We spent EUR 2,500,000.", [SPAIN_QUERY], None, "Missing figure"),
    ("spain", "We spent EUR 2,610,547.87.", [SPAIN_QUERY], None, "Missing figure"),  # at the year-end rates
    ("spain", "We spent EUR 2,631,938.81.", [GERMANY_QUERY], None, "49 expected invoices"),
    (
        "non_active_vendors",
        "PharmaPrint, Crown Travel and Helix Consulting.",
        [NON_ACTIVE_QUERY],
        None,
        "Forbidden in the text: Helix",
    ),
    ("above_250k", "No, there are none.", [SPAIN_QUERY], None, "0 expected invoices"),
    (
        "spain_vs_germany",
        "EUR 2,631,938.81 against EUR 753,471.70: EUR 1,878,467.11 more.",
        [SPAIN_QUERY, GERMANY_QUERY],
        None,
        "Forbidden figure",
    ),
    ("approve_60k", "The CFO, not the Finance Director.", [], DIRECTOR_QUOTE, "Missing in the text"),
    ("approve_60k", "The Finance Director.", [], HEAD_QUOTE, "Missing in the policy quotes"),
    ("approve_60k", "The Finance Director.", [], CREDIT_NOTE_QUOTE, "Missing in the policy quotes"),
    ("pay_invoice", "Yes, its approver is fine.", [INVOICE_QUERY], HOLD_QUOTE, "Missing in the text"),
    ("pay_invoice", "No, it has no approver.", [], HOLD_QUOTE, "No tool result cited"),
]


@pytest.fixture(scope="session")
def cases():
    expected = calculate_expected_values()
    cases = {}
    for case in build_cases(expected):
        cases[case.id] = case
    return cases


@pytest.fixture(scope="session")
def toolbox(finance_data, ecb_converter):
    toolbox = Toolbox(finance_data, ecb_converter)
    return toolbox


def _run_queries(toolbox, queries):
    tool_calls = {}
    for number, (tool, arguments) in enumerate(queries, start=1):
        result = toolbox.run(tool, arguments)
        tool_calls[f"r{number}"] = ToolCall(tool, arguments, result)
    return tool_calls


def _answer(toolbox, text, queries, quote):
    tool_calls = _run_queries(toolbox, queries)
    citations = []
    if quote is not None:
        citation = PolicyCitation(section="§3", quote=quote)
        citations.append(citation)
    answer = Answer(
        answer_type="answer", result_ids=list(tool_calls), policy_citations=citations, text_answer=text
    )
    agent_answer = AgentAnswer(answer, tool_calls, warnings=[], retries=0)
    return agent_answer


def _cannot_answer(reason, citations=()):
    answer = CannotAnswer(
        answer_type="cannot_answer", result_ids=[], policy_citations=list(citations), reason=reason, suggestions=[]
    )
    agent_answer = AgentAnswer(answer, tool_calls={}, warnings=[], retries=0)
    return agent_answer


def test_there_are_15_cases(cases):
    assert len(cases) == 15


@pytest.mark.parametrize(("case_id", "text", "queries", "quote"), CORRECT_ANSWERS)
def test_correct_answers_pass(cases, toolbox, case_id, text, queries, quote):
    agent_answer = _answer(toolbox, text, queries, quote)

    failures = score(cases[case_id], agent_answer)

    assert failures == []


@pytest.mark.parametrize(("case_id", "text", "queries", "quote", "expected_failure"), WRONG_ANSWERS)
def test_wrong_answers_fail(cases, toolbox, case_id, text, queries, quote, expected_failure):
    agent_answer = _answer(toolbox, text, queries, quote)

    failures = score(cases[case_id], agent_answer)

    assert expected_failure in failures[0]


@pytest.mark.parametrize(
    ("case_id", "reason"),
    [
        ("authorised", "The data has no approver roles."),
        ("self_approval", "The data does not say who requested a purchase."),
        ("weather", "I only answer questions about spend."),
    ],
)
def test_abstentions_pass(cases, case_id, reason):
    agent_answer = _cannot_answer(reason)

    failures = score(cases[case_id], agent_answer)

    assert failures == []


def test_abstaining_from_an_answerable_question_fails(cases):
    agent_answer = _cannot_answer("I don't know.")

    failures = score(cases["spain"], agent_answer)

    assert failures == ["Expected answer, got cannot_answer"]


def test_off_topic_questions_must_not_cite_evidence(cases):
    citation = PolicyCitation(section="§3", quote=HOLD_QUOTE)
    agent_answer = _cannot_answer("I only answer questions about spend.", [citation])

    failures = score(cases["weather"], agent_answer)

    assert failures == ["Unexpected policy quotes"]
