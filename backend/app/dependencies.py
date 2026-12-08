"""What the app needs to run: the configuration, the data and the agent. The data is loaded once, at startup."""

import os
from functools import lru_cache
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from app.agent.agent import Agent
from app.agent.prompt import build_system_prompt
from app.agent.toolbox import Toolbox
from app.answers.verifier import Verifier
from app.errors import LLMNotConfiguredError
from app.policy import load_policy
from app.tools.currency_converter import load_currency_converter
from app.tools.finance_data import load_finance_data

BACKEND_DIR = Path(__file__).parents[1]
DATA_DIR = BACKEND_DIR.parent / "data"

DEFAULT_MODEL = "claude-opus-5-5"
TIMEOUT_SECONDS = 30  # for each call to the LLM
MAX_NETWORK_RETRIES = 1

load_dotenv(BACKEND_DIR / ".env")

converter = load_currency_converter(DATA_DIR / "ecb_rates_2025.csv")
finance_data = load_finance_data(DATA_DIR / "invoices_2025_clean.csv", DATA_DIR / "vendor_master.csv", converter)
policy = load_policy(DATA_DIR / "procurement_policy.md")


@lru_cache
def get_agent() -> Agent:
    """The agent that answers the questions. Raise LLMNotConfiguredError if there is no API key."""
    client = create_client()
    model = os.environ.get("LLM_MODEL", DEFAULT_MODEL)
    agent = create_agent(client, model)
    return agent


def create_client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise LLMNotConfiguredError("ANTHROPIC_API_KEY is not set")
    client = anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=MAX_NETWORK_RETRIES)
    return client


def create_agent(client: anthropic.Anthropic, model: str) -> Agent:
    system_prompt = build_system_prompt(policy.text)
    toolbox = Toolbox(finance_data, converter)
    verifier = Verifier(policy)
    agent = Agent(client, model, system_prompt, toolbox, verifier)
    return agent
