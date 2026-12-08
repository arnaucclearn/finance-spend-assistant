"""Turns an answer of the agent into the response of `POST /ask`, attaching the evidence it cites."""

from app.agent.agent import AgentAnswer
from app.answers.schemas import Answer, CannotAnswer, PolicyCitation
from app.api_schemas import AskResponse, Basis, DataEvidence, Evidence


def build_ask_response(agent_answer: AgentAnswer) -> AskResponse:
    answer = agent_answer.answer
    data_evidence = _build_data_evidence(agent_answer)
    evidence = Evidence(policy=answer.policy_citations, data=data_evidence)
    basis = _basis(answer.policy_citations, data_evidence)
    if isinstance(answer, CannotAnswer):
        return _cannot_answer_response(answer, basis, agent_answer.warnings, evidence)
    return _answer_response(answer, basis, agent_answer.warnings, evidence)


def _build_data_evidence(agent_answer: AgentAnswer) -> list[DataEvidence]:
    """The results that the answer cites, with all their rows."""
    data_evidence = []
    for result_id, tool_call in agent_answer.tool_calls.items():
        if result_id not in agent_answer.answer.result_ids:
            continue
        result = tool_call.result
        item = DataEvidence(
            result_id=result_id,
            tool=tool_call.tool,
            arguments=tool_call.arguments,
            summary=result.summary,
            notes=result.notes,
            row_type=result.row_type,
            rows=result.rows,
        )
        data_evidence.append(item)
    return data_evidence


def _basis(policy_citations: list[PolicyCitation], data_evidence: list[DataEvidence]) -> Basis:
    has_policy = len(policy_citations) > 0
    has_data = len(data_evidence) > 0
    if has_policy and has_data:
        return "both"
    if has_policy:
        return "policy"
    if has_data:
        return "data"
    return "none"


def _answer_response(answer: Answer, basis: Basis, warnings: list[str], evidence: Evidence) -> AskResponse:
    response = AskResponse(
        status="answered",
        basis=basis,
        text=answer.text_answer,
        suggestions=[],
        warnings=warnings,
        evidence=evidence,
    )
    return response


def _cannot_answer_response(
    answer: CannotAnswer, basis: Basis, warnings: list[str], evidence: Evidence
) -> AskResponse:
    response = AskResponse(
        status="cannot_answer",
        basis=basis,
        text=answer.reason,
        suggestions=answer.suggestions,
        warnings=warnings,
        evidence=evidence,
    )
    return response
