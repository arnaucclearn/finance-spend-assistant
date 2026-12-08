# Finance spend assistant

A FastAPI + React app that answers questions about invoices and the procurement policy, showing the evidence for each answer. `SPEC.md` defines what to build: read it before coding. If it is wrong or ambiguous, ask.

## Layout

- `backend/`: FastAPI app and its tests (Python, uv, pytest)
- `frontend/`: React app (Vite, TypeScript, plain CSS, no state library)
- `evals/`: eval questions, expected answers and scoring script
- `data/`: invoices, vendors, policy and exchange rates

## Commands

Add each command here once it works. Run them from the repo root.

- Install: `uv sync --directory backend`
- Run the backend: `uv run --directory backend uvicorn app.main:app --reload`
- Test: `uv run --directory backend pytest -q`
- Lint: `uv run --directory backend ruff check . ../evals`
- Install the frontend: `npm --prefix frontend install`
- Run the frontend (needs the backend): `npm --prefix frontend run dev`
- Check and build the frontend: `npm --prefix frontend run build`
- Evals (calls the real LLM, costs money): `PYTHONPATH=backend uv run --project backend python evals/run_evals.py --label <name> --runs 3`

## Invariants

- The LLM never calculates: every total, share and conversion comes from a tool.
- Code builds the evidence: the LLM only cites result IDs and policy quotes.
- Never add amounts in different currencies: use the EUR amounts.
- Tools are read-only, and all pandas code stays in one module.
- Tests never call the real LLM; only the evals do.
- Expected eval answers never come from the app's data module.

## Workflow

- Talk to me in English.
- Work one step at a time and stop for my review after each. Run the tests before calling a step done.
- No features or dependencies outside the spec without asking.
- Keep it simple: I must be able to explain every line.
- Ask before each commit and each push, and wait for an explicit yes. No Claude attribution.

## Secrets

- The API key lives only in `backend/.env`. Never read or print it. The committed template is `backend/.env.example`.
- Only the backend calls the LLM. Nothing secret goes in `VITE_*` variables.

## Code style

Readability comes first; match the surrounding code.

- Short functions: one private helper per check, loop or responsibility; the public function only orchestrates them.
- No nested functions. Only public methods that use no object state can be a `@staticmethod`.
- One or two levels of indentation: use an early `return`/`continue` or extract a helper.
- Plain, explicit bodies over compact one-liners.
- Assign complex expressions to a named variable before passing or returning them. Complex conditions get a named boolean.
- Build objects one by one in named variables.
- Docs and docstrings describe the current design, not discarded alternatives.
