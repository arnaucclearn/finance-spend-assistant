"""Tests of `POST /ask` with a fake agent."""

import pytest
from fastapi.testclient import TestClient

from app.agent.agent import AgentAnswer, LLMError, LLMTimeoutError, NoVerifiedAnswerError, ToolCall
from app.agent.toolbox import Toolbox
from app.answers.schemas import Answer, CannotAnswer, PolicyCitation
from app.dependencies import get_agent
from app.main import app

SPAIN = {"country": ["Spain"]}
GERMANY = {"country": ["Germany"]}
CITATION = PolicyCitation(section="§3", quote="| 50,000.01 – 250,000 | Finance Director |")


class FakeAgent:
    """Replaces the agent. Returns the prepared answer, or raises it if it is an error."""

    def __init__(self):
        self.answer = None
        self.question = None

    def ask(self, question):
        self.question = question
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def agent():
    agent = FakeAgent()
    app.dependency_overrides[get_agent] = lambda: agent
    yield agent
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    client = TestClient(app)
    return client


@pytest.fixture
def tool_calls(finance_data, ecb_converter):
    toolbox = Toolbox(finance_data, ecb_converter)
    spain = toolbox.run("query_spend", SPAIN)
    germany = toolbox.run("query_spend", GERMANY)
    tool_calls = {"r1": ToolCall("query_spend", SPAIN, spain), "r2": ToolCall("query_spend", GERMANY, germany)}
    return tool_calls


def _answered(tool_calls, result_ids=(), citations=(), warnings=()):
    answer = Answer(
        answer_type="answer",
        result_ids=list(result_ids),
        policy_citations=list(citations),
        text_answer="The answer.",
    )
    agent_answer = AgentAnswer(answer, tool_calls, list(warnings), retries=0)
    return agent_answer


def _ask(client, question="How much?"):
    response = client.post("/ask", json={"question": question})
    return response


# Answers


def test_answer_with_its_evidence(client, agent, tool_calls):
    agent.answer = _answered(tool_calls, ["r1"], warnings=["A warning"])

    response = _ask(client)

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "answered"
    assert body["text"] == "The answer."
    assert body["suggestions"] == []
    assert body["warnings"] == ["A warning"]
    evidence = body["evidence"]["data"][0]
    assert evidence["result_id"] == "r1"
    assert evidence["tool"] == "query_spend"
    assert evidence["arguments"] == SPAIN
    assert evidence["summary"]["total_eur"] == 2631938.81
    assert evidence["row_type"] == "invoice"
    assert len(evidence["rows"]) == 49


def test_only_cited_results_are_evidence(client, agent, tool_calls):
    agent.answer = _answered(tool_calls, ["r2", "r2"])

    response = _ask(client)

    evidence = response.json()["evidence"]["data"]
    assert [item["result_id"] for item in evidence] == ["r2"]


def test_policy_evidence(client, agent, tool_calls):
    agent.answer = _answered(tool_calls, citations=[CITATION])

    response = _ask(client)

    assert response.json()["evidence"] == {
        "policy": [{"section": "§3", "quote": "| 50,000.01 – 250,000 | Finance Director |"}],
        "data": [],
    }


@pytest.mark.parametrize(
    ("result_ids", "citations", "basis"),
    [
        (["r1"], [], "data"),
        ([], [CITATION], "policy"),
        (["r1"], [CITATION], "both"),
    ],
)
def test_basis(client, agent, tool_calls, result_ids, citations, basis):
    agent.answer = _answered(tool_calls, result_ids, citations)

    response = _ask(client)

    assert response.json()["basis"] == basis


def test_cannot_answer(client, agent):
    answer = CannotAnswer(
        answer_type="cannot_answer",
        result_ids=[],
        policy_citations=[],
        reason="It is off-topic.",
        suggestions=["What is our total spend?"],
    )
    agent.answer = AgentAnswer(answer, tool_calls={}, warnings=[], retries=0)

    response = _ask(client)

    assert response.status_code == 200
    assert response.json() == {
        "status": "cannot_answer",
        "basis": "none",
        "text": "It is off-topic.",
        "suggestions": ["What is our total spend?"],
        "warnings": [],
        "evidence": {"policy": [], "data": []},
    }


# Questions


def test_question_is_stripped(client, agent, tool_calls):
    agent.answer = _answered(tool_calls, ["r1"])

    _ask(client, "  How much?  ")

    assert agent.question == "How much?"


def test_longest_question(client, agent, tool_calls):
    agent.answer = _answered(tool_calls, ["r1"])

    response = _ask(client, "x" * 500)

    assert response.status_code == 200


@pytest.mark.parametrize("question", ["", "   ", "x" * 501, None])
def test_invalid_question(client, agent, question):
    response = _ask(client, question)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_question"
    assert agent.question is None


# Errors


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (LLMError("secret detail"), 502, "llm_error"),
        (NoVerifiedAnswerError("secret detail"), 502, "no_verified_answer"),
        (LLMTimeoutError("secret detail"), 504, "llm_timeout"),
    ],
)
def test_errors(client, agent, error, status, code):
    agent.answer = error

    response = _ask(client)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "secret detail" not in response.text


def test_without_an_api_key_only_ask_fails(client):
    ask_response = _ask(client)
    summary_response = client.get("/summary")

    assert ask_response.status_code == 503
    assert ask_response.json()["error"]["code"] == "llm_not_configured"
    assert summary_response.status_code == 200
