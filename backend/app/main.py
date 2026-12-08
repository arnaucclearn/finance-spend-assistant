"""The API."""

import logging
from typing import Annotated

from fastapi import Depends, FastAPI

from app.agent.agent import Agent
from app.api_schemas import AskRequest, AskResponse, Summary
from app.ask_response import build_ask_response
from app.dependencies import finance_data, get_agent
from app.errors import add_error_handlers

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Finance spend assistant")
add_error_handlers(app)


@app.get("/summary")
def get_summary() -> Summary:
    """Total spend, by currency and by vendor status."""
    summary = finance_data.summarize()
    return summary


@app.post("/ask")
def ask(request: AskRequest, agent: Annotated[Agent, Depends(get_agent)]) -> AskResponse:
    """Answer a question, with the evidence."""
    agent_answer = agent.ask(request.question)
    response = build_ask_response(agent_answer)
    return response
