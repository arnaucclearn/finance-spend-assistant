# Finance spend assistant

Ask questions about the 2025 invoices and the procurement policy, and see the evidence behind each answer. FastAPI backend, React frontend, Claude as the LLM.

## Setup

You need [uv](https://docs.astral.sh/uv/) and Node 22.12 or later. uv installs Python 3.12 if it is missing.

```bash
uv sync --directory backend
npm --prefix frontend install
cp backend/.env.example backend/.env    # then add your Anthropic API key
```

Run each in its own terminal, then open http://localhost:5173:

```bash
uv run --directory backend uvicorn app.main:app --reload
npm --prefix frontend run dev
```

**LLM:** Claude Opus 5.5, through the Anthropic API. Set `LLM_MODEL` to change it. Without a key, the summary panel still works and questions return a clear error.

To run the tests and the evals:

```bash
uv run --directory backend pytest -q    # tests: never call the LLM
PYTHONPATH=backend uv run --project backend python evals/run_evals.py --label test    # evals: 15 real questions, about $0.20
```

## Write-up

### What I built

The principle: **the LLM interprets and explains; code calculates and proves.**

- **One LLM loop**, with the full policy in its prompt and four read-only data tools. There is no router: the LLM chooses the tools, so it can change course after seeing the data.
- **Evidence built by code:** the LLM only cites result IDs, and code attaches the rows behind them.
- **A verifier:** it rejects invented quotes and result IDs, and warns about figures that are not in the evidence.

### What I left out

I put verifiable answers before features. Still missing, in order of importance:

1. **Conversation memory:** follow-ups like "and in Germany?" do not work, because each answer relies only on its own evidence.
2. **Claim checking:** the verifier proves that evidence exists, not that it supports each sentence.
3. **Prompt injection tests:** read-only tools limit the damage to a misleading answer, but I have not tested attacks.
4. **Approval tiers in code:** the LLM compares amounts with the bands in §3. I'd use a table owned by Finance.
5. **Comparisons:** the assistant gives two totals, but not their difference.

### How I'd evaluate it

- **Answer quality:** questions with known answers, calculated without the app's data code. Each runs several times, and code scores the conclusion, the figures and the evidence. I built a first version, with 15 questions and 3 runs.
- **Hallucinations:** the verifier checks every answer. The key metric is *wrong answers with no warning*. In production, I'd add a small entailment model to check each claim, and regular reviews by Finance.

| | Sonnet 5.5 | Haiku 5.5 | Opus 5.5 |
|---|---|---|---|
| Passed | 35/45 | 45/45 | **45/45** |
| Answers with a warning | 3 | 7 | **1** |
| Cost per answer | $0.011 | $0.0004 | $0.014 |

**Abstention:** no model refused a question it could answer (over-abstention) or answered one it should refuse (under-abstention), although only three questions test the second.

I chose Opus: Sonnet kept calling tools until it hit the limit, and Haiku followed the rules less closely. The score is optimistic, because I tuned on these questions. Reading the answers, I found an Opus mistake that nothing caught: it assigned two invoices to the wrong approval tier.

### What production needs

- **Real data:** the finance warehouse instead of CSVs, and daily ECB rates.
- **Audit trail (§8.2):** each question already logs its tool calls, answer and model. Add the user, prompt version and data version.
- **Access control:** single sign-on, and permissions by cost center.
- **Cost:** 200 users asking 10 questions a day would cost about $600 a month with Opus, or $18 with Haiku.

## Time spent and next steps

About 4.5 hours, across an afternoon and a night. Next, I'd work through the list of what I left out, and grow the evals with real questions from Finance.

## How I worked with AI

I built this with Claude Code. [SPEC.md](SPEC.md) and [CLAUDE.md](CLAUDE.md) guided it, the hooks in [.claude](.claude) protect secrets and run the tests, and [PROMPTS.md](PROMPTS.md) summarises the debates that shaped the design.
