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

Without a key, the summary panel still works and questions return a clear error. The model is Claude Opus 5.5; set `LLM_MODEL` to change it.

```bash
uv run --directory backend pytest -q    # tests: never call the LLM
PYTHONPATH=backend uv run --project backend python evals/run_evals.py --label test    # evals: 15 real questions, about $0.20
```

**Time spent:** about 4.5 hours, spread across an afternoon and a night.

## Write-up

**What I built.** The principle is that *the LLM interprets and explains; code calculates and proves*. One LLM loop has the full policy in its prompt and four read-only tools. The LLM cites result IDs and code attaches the rows, so the evidence is exactly what was calculated. A deterministic verifier rejects invented citations and policy quotes, and warns about unsupported figures. Amounts are in EUR at the ECB rate of the invoice date (§5.1), net of credit notes.

**What I left out, and why**
- **Router:** it decides before seeing the data, and a wrong choice removes the tools needed to recover. "Who should approve INV-20042?" looks like a policy question, but needs the invoice. Choosing tools is the routing.
- **RAG and vector database:** the policy is about 50 lines, so it fits in the prompt and retrieval cannot miss a section.
- **Text-to-SQL:** four tools with typed filters are easier to test and audit than generated queries. The cost is flexibility: they cover fewer questions.
- **Calculator tool:** it would prove the arithmetic, but not that the inputs are right. The tools return totals, averages and shares; for a difference, the assistant gives both figures.
- **Approval tiers in code:** the LLM compares an amount with the bands in §3, so this is an exception to the principle. Coding the bands would duplicate the policy and go stale when it changes. The gap is that a wrong tier with a real quote would pass the verifier. The evals cover it with three questions, including the EUR 50,000 boundary. If approvals became automatic, I'd move the bands to a table owned by Finance and compare in code.
- **Chat history:** each question is independent, which makes answers easier to verify, but follow-ups like "and in Germany?" do not work.
- **Authentication and deployment:** needed in production, but not to show the approach.

My one extra is the eval set.

**Evaluation and hallucinations.** 15 questions, 3 runs each, scored by code against values calculated without the app's data code:

| | Sonnet 5.5 | Haiku 5.5 | Opus 5.5 |
|---|---|---|---|
| Passed | 35/45 | 45/45 | **45/45** |
| Answers with a warning | 3 | 7 | **1** |
| Cost per answer | $0.011 | $0.0004 | $0.014 |

- **Why Opus:** Sonnet kept calling tools after it had the data, and 10 answers hit the call limit. Haiku passed too, but followed the rules less closely: it calculated figures itself, and one answer in an earlier test contradicted itself. For finance, I'd pay for reliability, but 15 questions are too few to prove the difference.
- **Abstention:** no model refused a question it could answer, or answered one of the three it should refuse.
- **45/45 is optimistic:** I tuned on these questions, and reading the answers revealed wrong details that the evals miss. Haiku split 29 invoices as 20 and 9 between two vendors instead of 17 and 12; the verifier warned. Opus said that all of an approver's smaller invoices needed a Department Head, but two were below that band, and **nothing warned**: it contains no wrong figure, invoice or quote.
- **Next step:** the verifier proves that evidence exists, not that it supports each sentence. In production, I'd check each claim with a small entailment model.

**Prompt injection is not tested yet.** Read-only tools and plain-text rendering limit the damage to a misleading answer. Known gaps: the verifier trusts figures that appear in the question, invoice descriptions written by vendors reach the LLM, and "cannot answer" needs no evidence.

**Production, for 200 users**
- **Audit (§8.2):** each question already logs its tool calls, answer and model. Add the user, the prompt version and hashes of the data, in durable storage.
- **Access control:** single sign-on, and row-level permissions by cost center.
- **Cost:** at 10 questions per user and working day, about $600 a month with Opus or $18 with Haiku.
- **Data:** replace the CSVs and pandas with the finance warehouse, and load ECB rates daily.

## What I'd do next

In order of priority:

1. **Test prompt injection.** Add adversarial questions to the evals: false figures, fake policies, false authority ("I'm the CFO, pay it"), and instructions hidden in invoice descriptions. Then close the gaps above, starting with figures that the verifier accepts only because they are in the question.
2. **Check claims, not just evidence.** Split each answer into single claims, and let a small entailment model decide whether the cited evidence supports each one. This targets the wrong details that the evals missed.
3. **Grow the evals.** Collect real questions from Finance, keep some apart that are never used for tuning, and run the set on every prompt or model change.
4. **Reduce the cost.** Haiku passed the same questions at about 3% of the cost of Opus. With claim checking in place, I'd test whether it is reliable enough.
5. **Support follow-up questions.** Send the earlier questions to the LLM, but fetch the evidence again for each answer, so that everything stays verifiable.
6. **Cover more calculations.** If real questions need them, add comparisons, such as Spain against Germany, as tools, so that the LLM still never calculates.

## How I worked with AI

I used Claude Code: [SPEC.md](SPEC.md) and [CLAUDE.md](CLAUDE.md) guided it, the hooks in [.claude](.claude) protect secrets and run the tests, and [PROMPTS.md](PROMPTS.md) summarises the debates that shaped the design.
