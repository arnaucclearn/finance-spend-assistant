import { formatCount, formatEur, formatName, formatValue } from "../format";
import type { DataEvidence, Evidence, PolicyCitation, ResultSummary, RowType, SpendGroup } from "../types";
import { RowsTable } from "./RowsTable";

const ROW_NAMES: Record<RowType, string> = {
  invoice: "invoice",
  vendor: "vendor",
  exchange_rate: "exchange rate",
};

/** What the answer is based on. It starts collapsed. */
export function EvidenceView({ evidence }: { evidence: Evidence }) {
  return (
    <div className="evidence">
      {evidence.policy.length > 0 && <PolicyView citations={evidence.policy} />}
      {evidence.data.map((item) => (
        <DataView key={item.result_id} item={item} />
      ))}
    </div>
  );
}

function PolicyView({ citations }: { citations: PolicyCitation[] }) {
  const sections = new Set(citations.map((citation) => citation.section));
  const sectionList = [...sections].join(", ");
  return (
    <details>
      <summary>Policy: {sectionList}</summary>
      {citations.map((citation) => (
        <blockquote key={citation.section + citation.quote}>
          <strong>{citation.section}</strong> {citation.quote}
        </blockquote>
      ))}
    </details>
  );
}

function DataView({ item }: { item: DataEvidence }) {
  return (
    <details>
      <summary>Data: {dataTitle(item)}</summary>
      <Filters filters={item.arguments} />
      {item.notes.length > 0 && <p>Notes: {item.notes.join(". ")}.</p>}
      <Totals summary={item.summary} />
      {item.summary.groups !== undefined && <GroupsTable groups={item.summary.groups} />}
      <RowsTable rows={item.rows} rowType={item.row_type} />
    </details>
  );
}

function dataTitle(item: DataEvidence): string {
  const rowCount = formatCount(item.rows.length, ROW_NAMES[item.row_type]);
  return `${rowCount} (${formatName(item.tool)})`;
}

function Filters({ filters }: { filters: DataEvidence["arguments"] }) {
  const names = Object.keys(filters);
  if (names.length === 0) {
    return <p>Filters: none</p>;
  }
  return (
    <p>
      Filters:{" "}
      {names.map((name) => (
        <span className="filter" key={name}>
          {formatName(name)}: {formatFilter(filters[name])}
        </span>
      ))}
    </p>
  );
}

function formatFilter(value: DataEvidence["arguments"][string]): string {
  if (Array.isArray(value)) {
    return value.join(", ");
  }
  return formatValue(value);
}

function Totals({ summary }: { summary: ResultSummary }) {
  if (summary.total_eur === undefined || summary.invoice_count === undefined) {
    return null;
  }
  return (
    <p>
      Total of all matching invoices: {formatEur(summary.total_eur)} ({formatCount(summary.invoice_count, "invoice")})
    </p>
  );
}

function GroupsTable({ groups }: { groups: SpendGroup[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Group</th>
            <th className="number">Invoices</th>
            <th className="number">Spend</th>
            <th className="number">Share of total</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((group) => (
            <tr key={group.group}>
              <td>{group.group}</td>
              <td className="number">{group.invoice_count}</td>
              <td className="number">{formatEur(group.total_eur)}</td>
              <td className="number">{group.share_pct === null ? "—" : `${group.share_pct}%`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
