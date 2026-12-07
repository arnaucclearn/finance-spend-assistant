import pytest
from pydantic import ValidationError

from app.answers.schemas import Answer, CannotAnswer, PolicyCitation
from app.answers.verifier import Verifier
from app.tools.currency_tool import convert_currency
from app.tools.schemas import ConversionQuery, InvoiceQuery, SpendQuery

QUESTION = "What is our total spend?"
APPROVER_CITATION = PolicyCitation(section="§3", quote="| 50,000.01 – 250,000 | Finance Director |")


@pytest.fixture
def verifier(policy):
    verifier = Verifier(policy)
    return verifier


@pytest.fixture
def results(finance_data, ecb_converter):
    conversion = ConversionQuery(amount=45000, from_currency="GBP", to_currency="EUR")
    results = {
        "r1": finance_data.query_spend(SpendQuery(country=["Spain"], group_by="vendor")),
        "r2": finance_data.find_invoices(InvoiceQuery(invoice_number="INV-20005")),
        "r3": convert_currency(conversion, ecb_converter),
    }
    return results


def _answer(text, result_ids=(), citations=()):
    answer = Answer(
        answer_type="answer",
        result_ids=list(result_ids),
        policy_citations=list(citations),
        text_answer=text,
    )
    return answer


# Output schema


def test_answer_needs_evidence():
    with pytest.raises(ValidationError, match="at least one"):
        _answer("We spent a lot")


def test_rejects_a_trivial_quote():
    with pytest.raises(ValidationError):
        PolicyCitation(section="§3", quote="EUR")


# Hard checks


def test_accepts_a_good_answer(verifier, results):
    answer = _answer("We spent EUR 2,631,938.81 on 49 invoices.", ["r1"])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.errors == []
    assert verification.warnings == []


def test_unknown_result_is_an_error(verifier, results):
    answer = _answer("We spent a lot.", ["r7"])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.errors == ["Result r7 does not exist"]


def test_invented_quote_is_an_error(verifier, results):
    citation = PolicyCitation(section="§3", quote="The CEO approves every invoice")
    answer = _answer("The CEO.", citations=[citation])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.errors == ['Quote not found in §3: "The CEO approves every invoice"']


def test_unknown_section_is_an_error(verifier, results):
    citation = PolicyCitation(section="§12", quote="The CEO approves every invoice")
    answer = _answer("The CEO.", citations=[citation])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.errors == ["Section §12 does not exist in the policy"]


# Figures


def test_figure_that_appears_nowhere_is_a_warning(verifier, results):
    answer = _answer("We spent EUR 999,999.99, yes, EUR 999,999.99.", ["r1"])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.errors == []
    assert verification.warnings == ["The figure 999,999.99 is not in the evidence"]


def test_figure_from_an_uncited_result_is_a_warning(verifier, results):
    answer = _answer("We spent EUR 2,631,938.81.", ["r2"])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.warnings == ["The figure 2,631,938.81 is not in the evidence"]


def test_figures_can_come_from_the_question_and_the_cited_policy(verifier, results):
    question = "Who can approve EUR 60,000?"
    answer = _answer("EUR 60,000 is above EUR 50,000: the Finance Director.", citations=[APPROVER_CITATION])

    verification = verifier.verify(answer, results, question)

    assert verification.warnings == []


def test_figure_from_an_uncited_policy_section_is_a_warning(verifier, results):
    answer = _answer("Invoices need a PO from EUR 1,000.", citations=[APPROVER_CITATION])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.warnings == ["The figure 1,000 is not in the evidence"]


def test_figures_can_come_from_the_notes(verifier, results):
    question = "How much is GBP 45,000 in EUR?"
    answer = _answer("EUR 51,570.02, as 1 GBP = 1.146 EUR on 31 December 2025.", ["r3"])

    verification = verifier.verify(answer, results, question)

    assert verification.warnings == []


# Invoice numbers


def test_invoice_that_is_not_in_the_evidence_is_a_warning(verifier, results):
    answer = _answer("This is about INV-20001.", ["r2"])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.warnings == ["The invoice INV-20001 is not in the evidence"]


def test_invoices_can_come_from_the_evidence(verifier, results):
    answer = _answer("This is about INV-20005.", ["r2"])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.warnings == []


def test_invoices_can_come_from_the_question(verifier, results):
    answer = _answer("INV-99999 does not exist.", ["r2"])

    verification = verifier.verify(answer, results, "Can we pay INV-99999?")

    assert verification.warnings == []


# Policy sections


def test_section_that_is_not_cited_is_a_warning(verifier, results):
    answer = _answer("The Finance Director (§3). Self-approval is prohibited (§7.2).", citations=[APPROVER_CITATION])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.warnings == ["The section §7.2 is not in the evidence"]


@pytest.mark.parametrize(
    ("cited", "mentioned"),
    [
        ("§3.1", "§3.1"),
        ("§3", "§3.1"),
        ("§3.1", "§3"),
    ],
)
def test_sections_can_be_cited_by_their_parent_or_subsection(verifier, results, cited, mentioned):
    citation = PolicyCitation(section=cited, quote="Invoices lacking an approver record must be held")
    answer = _answer(f"Hold it, as {mentioned} says.", citations=[citation])

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.warnings == []


def test_sections_can_come_from_the_question(verifier, results):
    answer = _answer("The policy has no §12.", citations=[APPROVER_CITATION])

    verification = verifier.verify(answer, results, "What does §12 say?")

    assert verification.warnings == []


# Abstentions


def test_reason_is_checked_too(verifier, results):
    answer = CannotAnswer(
        answer_type="cannot_answer",
        result_ids=[],
        policy_citations=[],
        reason="I only know that we spent EUR 123.45.",
        suggestions=[],
    )

    verification = verifier.verify(answer, results, QUESTION)

    assert verification.warnings == ["The figure 123.45 is not in the evidence"]
