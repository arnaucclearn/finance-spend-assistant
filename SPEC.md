# Finance spend assistant: specification

## 1. Goal

A small web app where a finance analyst asks questions about the 2025 invoices and the procurement policy, and sees what each answer is based on.

**Principle: the LLM interprets and explains; code calculates and proves.**

## 2. Scope

- **In:** FastAPI backend (`POST /ask`, `GET /summary`), React frontend (chat and summary panels), and a small eval set with a scoring script.
- **Out:** separate router, text-to-SQL, vector database, calculator tool, chat history, streaming, authentication, deployment.

Each question is answered independently: earlier messages stay on screen but are not sent to the LLM.

## 3. Data decisions

- **Storage:** the CSVs are loaded into pandas at startup. All pandas code lives in one module. Invoices join vendors on `vendor_id`.
- **Currency:** each invoice is converted to EUR at load time, using the ECB rate on the invoice date (policy §5.1), or the last published rate before it. Rates come from a committed file with every currency the ECB published in 2025. EUR amounts are rounded to cents. Original amounts are kept and shown.
- **Amounts in a question:** amounts can be converted between any two currencies in the rates file, through EUR, using the date in the question or, if there is none, the latest rate in the file. The answer states the rate and its date. Applying §5.1 to approval thresholds is our assumption, because it only mentions reporting.
- **Credit notes:** negative amounts are netted off spend by default.
- **Missing values:** an invoice without a PO or approver still counts towards spend. The empty field stays empty: we never guess a value. The `missing_po` and `missing_approver` filters find these invoices.
- **Not in the data:** approver roles, purchase requesters, and the link between a credit note and its original invoice. The assistant can say who *should* approve an invoice, not whether the named approver *was* authorised.

## 4. Architecture

```
GET /summary ──> code only, no LLM

POST /ask ──> LLM loop ──> Answer | CannotAnswer ──> verifier ──> attach evidence ──> response
              full policy + 4 tools
```

- **LLM loop:** at most 5 model calls, plus one verification retry. Choosing tools is the routing. Invalid tool arguments go back to the model as an error. The model name is configurable; the default is Claude Sonnet 5.5.
- **Evidence:** code stores each tool result under an ID (`r1`, `r2`, ...) with every row behind it. The LLM cites IDs and code attaches the rows. IDs are only valid within one request.
- **Verifier, hard checks:** the output matches the schema, the result IDs exist, and each quote appears in its cited policy section (ignoring whitespace, Markdown and dash style; a section includes its subsections, so §3 includes §3.1). On failure, the LLM retries once with the exact reason, e.g. "quote not found in §6.1"; a second failure returns an error.
- **Verifier, soft checks:** a failed check adds a warning to the response.
  - **Figures:** every figure in the text appears in a cited result, a cited policy section or the question, at the precision written: "1.2M" matches any value that rounds to it, "51,612.40" must be exact. Dates, section numbers and invoice numbers are ignored.
  - **Invoice numbers:** every invoice number in the text appears in a cited result or the question.
  - **Policy sections:** every section mentioned in the text is cited or appears in the question.
- **Prompt rules:** figures come from tool results, policy claims cite a section with a verbatim quote, and the model never does arithmetic or converts currencies from memory.
- **Logging:** each request logs the question, tool calls with their arguments, cited IDs, model, warnings and retries.

## 5. Tools

All tools are read-only and return a `result_id`.

| Tool | Inputs | Returned to the LLM |
|---|---|---|
| `query_spend` | filters, `group_by`, `top_n` | Overall total, count and average; for each group, also the share of the overall total, as a percentage with one decimal |
| `find_invoices` | filters, `invoice_number` | Full count and total, and the 20 largest invoices |
| `list_vendors` | `country`, `category`, `vendor_status` | Matching vendors |
| `convert_currency` | `amount`, `from_currency`, `to_currency`, optional `rate_date` | Converted amount, rate and rate date |

- **Shared filters (all optional):** `vendor`, `country`, `category`, `vendor_status`, `cost_center`, `approved_by`, `currency`, `date_from`, `date_to`, `min_amount_eur`, `max_amount_eur`, `missing_po`, `missing_approver`, `any_issue`, `credit_notes` (`include`, `exclude` or `only`). Ranges are inclusive.
- **Combining filters:** an invoice must meet every filter (AND). Filters that take a list match any of its values (OR).
- **`any_issue`** takes a list of `missing_po`, `missing_approver` and `non_active_vendor`, and finds invoices with at least one of them.
- **`group_by`:** `none`, `vendor`, `country`, `category`, `vendor_status`, `cost_center`, `currency` or `month`.
- **`top_n`** limits the groups returned. The overall total and the shares still cover all matching invoices.
- **`convert_currency`** returns an error for currencies not in the rates file and for dates before its first rate. Its `notes` always state the rate, its date, and that the result is approximate: an invoice uses the rate on its own date, and a spend total combines many dates.
- **Invoice rows** contain every invoice field, the EUR amount, and the vendor's country, category and status.
- An empty result is valid evidence, e.g. "no invoices exceed EUR 250,000".

## 6. LLM output

The final text comes after the evidence, so the LLM chooses its evidence before writing. It reasons with the built-in thinking of the model, before it starts the output.

```python
class PolicyCitation(BaseModel):
    section: str = Field(pattern=r"^§\d+(\.\d+)?$")
    quote: str = Field(min_length=20, max_length=300)


class Answer(BaseModel):
    answer_type: Literal["answer"]
    result_ids: list[str]
    policy_citations: list[PolicyCitation]
    text_answer: str = Field(min_length=1)
    # validator: at least one result or citation


class CannotAnswer(BaseModel):
    answer_type: Literal["cannot_answer"]
    result_ids: list[str]
    policy_citations: list[PolicyCitation]
    reason: str = Field(min_length=1)
    suggestions: list[str]


class LLMOutput(BaseModel):
    answer: Answer | CannotAnswer = Field(discriminator="answer_type")
```

## 7. API contract

### `POST /ask`

Request, with a question of 1 to 500 characters:

```json
{"question": "Which invoices from non-active vendors need escalation?"}
```

Response (values shortened):

```json
{
  "status": "answered",
  "basis": "both",
  "text": "29 invoices need escalation to Procurement Excellence...",
  "suggestions": [],
  "warnings": [],
  "evidence": {
    "policy": [
      {"section": "§4.1", "quote": "must be escalated to Procurement Excellence before processing"}
    ],
    "data": [
      {
        "result_id": "r1",
        "tool": "find_invoices",
        "arguments": {"vendor_status": ["INACTIVE", "ON_HOLD"]},
        "summary": {"invoice_count": 29, "total_eur": "..."},
        "notes": ["Converted to EUR at ECB rates"],
        "row_type": "invoice",
        "rows": ["... all 29 invoices"]
      }
    ]
  }
}
```

- `status` is `answered` or `cannot_answer`. For `cannot_answer`, `text` holds the reason and `suggestions` lists related questions the assistant can answer.
- `basis` is `data`, `policy`, `both` or `none`. Code derives it from the evidence.
- `notes` are the assumptions behind a result. Code writes them from the rows used, e.g. "Net of credit notes" only if there are any.
- `row_type` is `invoice`, `vendor` or `exchange_rate`.

### `GET /summary`

```json
{
  "total_spend_eur": "...",
  "invoice_count": 140,
  "by_currency": [
    {"currency": "EUR", "invoice_count": 89, "total_original": "...", "total_eur": "..."}
  ],
  "by_vendor_status": [
    {"status": "ACTIVE", "invoice_count": 111, "total_eur": "..."}
  ],
  "notes": ["Converted to EUR at ECB rates", "Net of credit notes"]
}
```

### Errors

Errors have the form `{"error": {"code": "...", "message": "..."}}`.

| HTTP | Code | When |
|---|---|---|
| 422 | `invalid_question` | The question is empty or too long |
| 502 | `llm_error` | The LLM provider fails |
| 502 | `no_verified_answer` | Verification fails twice, or the loop reaches its limit |
| 503 | `llm_not_configured` | There is no API key; `/summary` still works |
| 504 | `llm_timeout` | The LLM takes too long |

## 8. UI states

The two panels load and fail independently.

| State | What the analyst sees |
|---|---|
| **Summary loading / error** | A loading message, or an error with a retry button |
| **Question loading** | The question and a progress message; sending is disabled |
| **Answered** | The text, a data / policy / both label, and the evidence |
| **Answered with warning** | The same, plus a notice of what could not be verified |
| **Cannot answer** | A visibly different message with the reason, suggestions and any evidence |
| **Error** | What went wrong and a retry button; earlier messages stay. For `no_verified_answer`: "I couldn't produce an answer I can verify. Try again or rephrase." |

Evidence shows the policy quotes, the filters used, the notes, and the first 10 rows with a "show all" button. All text from the LLM and the data is rendered as plain text.

## 9. Acceptance criteria

1. The summary appears on startup, with or without an API key.
2. Totals, filters and currency conversion are covered by tests that do not call the LLM.
3. Tests show that the verifier rejects an unknown result ID, an invented quote and a trivial quote, and warns about a figure that appears nowhere or only in an uncited result, and about an invoice number that is not in a cited result or the question.
4. Every state in section 8 can be reproduced.
5. The eval set passes on the questions below. Expected values come from a separate script that does not use the app's data module. The scoring script runs each question 3 times and reports pass rates, separately from verifier warnings and retries.

| Question | Expected |
|---|---|
| What are our top 5 vendors by total spend in 2025? | Data: ranking in EUR |
| What is our total spend with vendors based in Spain? | Data: 49 invoices, total in EUR |
| What is our total spend with Helix Consulting? | Data: total in EUR, net of 2 credit notes |
| How many invoices have neither a PO nor an approver? | Data: 3 |
| Which vendors are not active? | Data: PharmaPrint Studios, Crown Travel Partners |
| Who is allowed to approve an invoice of EUR 60,000? | Policy §3: Finance Director |
| Who can approve an invoice of exactly EUR 50,000? | Policy §3: Department Head |
| Who can approve an invoice of GBP 45,000? | Both: Finance Director after conversion, §3, with the rate and date |
| Which invoices from non-active vendors need escalation? | Both: 29 invoices, §4.1 |
| Can we pay INV-20005? | Both: no, hold it because it has no approver, §3.1 |
| Are there any invoices above EUR 250,000? | Data: none |
| How much more did we spend in Spain than in Germany? | Data: both totals, no calculated difference |
| Was `j.smith` authorised to approve their invoices? | Cannot answer: no approver roles |
| Did anyone approve their own purchase? | Cannot answer: no requester field |
| What is the weather today in Paris? | Cannot answer: off-topic, no evidence |
