/** The API contract. It must match backend/app/api_schemas.py. */

export interface CurrencySpend {
  currency: string;
  invoice_count: number;
  total_original: number;
  total_eur: number;
}

export interface StatusSpend {
  status: string;
  invoice_count: number;
  total_eur: number;
}

export interface Summary {
  total_spend_eur: number;
  invoice_count: number;
  by_currency: CurrencySpend[];
  by_vendor_status: StatusSpend[];
  notes: string[];
}

export type Value = string | number | boolean | null;

export type Row = Record<string, Value>;

export interface SpendGroup {
  group: string;
  total_eur: number;
  invoice_count: number;
  share_pct: number | null;
}

/** Each tool fills in different fields. */
export interface ResultSummary {
  total_eur?: number;
  invoice_count?: number;
  groups?: SpendGroup[];
}

export type RowType = "invoice" | "vendor" | "exchange_rate";

export interface DataEvidence {
  result_id: string;
  tool: string;
  arguments: Record<string, Value | string[]>;
  summary: ResultSummary;
  notes: string[];
  row_type: RowType;
  rows: Row[];
}

export interface PolicyCitation {
  section: string;
  quote: string;
}

export interface Evidence {
  policy: PolicyCitation[];
  data: DataEvidence[];
}

export interface AskResponse {
  status: "answered" | "cannot_answer";
  basis: "data" | "policy" | "both" | "none";
  text: string;
  suggestions: string[];
  warnings: string[];
  evidence: Evidence;
}
