# How I worked with AI

I built this project with Claude Code, which wrote most of the code. We agreed a spec first, then worked one step at a time, and I reviewed and approved each one.

| What | Where |
|---|---|
| What to build | [SPEC.md](SPEC.md) |
| How Claude should work here | [CLAUDE.md](CLAUDE.md) |
| Permission rules, and hooks that protect secrets and run the linter and tests | [.claude/](.claude) |
| The assistant's own system prompt | [backend/app/agent/prompt.py](backend/app/agent/prompt.py) |

My prompts were mostly short questions and objections in a long conversation. Instead of a transcript, these are the debates that shaped the design, summarised.

## 1. Should a router classify each question first?

- **My proposal:** an LLM router to classify each question and choose its tools and answer schema, plus a deterministic verifier.
- **Claude's objection:** a router decides before seeing any data, and a wrong choice removes the tools needed to recover. The verifier, though, should be a core component.
- **Outcome:** one loop with all the tools, and the verifier at the center.

## 2. Should the LLM have a calculator?

- **My proposal:** a tool for any arithmetic, so that every figure can be traced to a tool result.
- **Claude's objection:** it proves the arithmetic, not that the inputs are right.
- **Outcome:** no calculator. The data tools return totals, averages and shares.

## 3. Should the answer include a `reasoning` field?

- **My design:** a `reasoning` field at the start of the output schema. LLMs write from left to right, so each field conditions the next ones.
- **The risk:** while building the loop, Claude found in Anthropic's documentation that Sonnet 5.5 may refuse a request that asks it to write out its internal reasoning (`stop_reason: "refusal"`). For the analyst, that would mean a valid question with no answer.
- **Outcome:** we removed the field before it caused any refusal, and left the reasoning to the model's built-in thinking. The left-to-right principle stayed: the LLM still chooses its evidence before writing the text.

## 4. Can we leave out currency conversion?

- **Claude's proposal:** answer only about amounts in the data, to keep the scope small.
- **My objection:** not being able to answer "Who can approve an invoice of GBP 45,000?" is too big a limitation.
- **Outcome:** a tool that converts between any two currencies and states the rate. It can change the answer: GBP 45,000 exceeds EUR 50,000, so it needs a different approver.

## 5. Do the filters need OR?

- **My observation:** the filters could only be combined with AND.
- **The debate:** Claude proposed an extra filter. I questioned whether the tool already had too many parameters for a model, and whether OR questions were common enough.
- **Outcome:** they are rare for spend but common for compliance: "Which invoices can't be paid?" means no approver *or* a non-active vendor. We added one filter for those cases instead of general AND/OR logic.

## 6. Is searching for known names a good check?

- **Claude's proposal:** the verifier looked for vendors and approvers in the answer, using fixed lists of names.
- **My objection:** it's brute force and doesn't scale. I asked Claude to compare it with industry practice.
- **Outcome:** its research supported the objection. We kept the check only for invoice numbers, which need no list, and left claim-level checking for production.

## 7. Why won't the agent stop calling tools?

With Sonnet 5.5, the agent got the data it needed and then kept making pointless calls, until some questions failed.

| Attempt | Result |
|---|---|
| Remove an empty field from the tool results | Not solved |
| Tell the model not to repeat queries | Not solved |
| **Build the evals before any more fixes** (my proposal) | 34/45: 10 of the 11 failures hit the call limit |
| Stop forcing the JSON output | Not solved |
| Raise the thinking effort | Not solved |
| **Try another model** (my proposal) | **Solved:** Opus and Haiku passed 45/45 |

- **Why evals first:** we were tuning on a few questions without seeing the effect on the rest.
- **The workaround I rejected:** Claude proposed forbidding tools on the last call, to force an answer. That hid the problem, because the unnecessary calls were still there.
