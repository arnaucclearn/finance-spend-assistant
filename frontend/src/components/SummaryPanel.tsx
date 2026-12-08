import { useEffect, useState } from "react";
import { errorMessage, getSummary } from "../api";
import { formatCount, formatEur } from "../format";
import type { Summary } from "../types";

/** The spend of the whole year. It loads on startup. */
export function SummaryPanel() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      const loadedSummary = await getSummary();
      setSummary(loadedSummary);
    } catch (loadError) {
      setError(errorMessage(loadError));
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <aside className="summary">
      <h1>2025 spend</h1>
      <SummaryContent summary={summary} error={error} onRetry={load} />
    </aside>
  );
}

interface SummaryContentProps {
  summary: Summary | null;
  error: string | null;
  onRetry: () => void;
}

function SummaryContent({ summary, error, onRetry }: SummaryContentProps) {
  if (error !== null) {
    return (
      <div className="error" role="alert">
        <p>{error}</p>
        <button onClick={onRetry}>Retry</button>
      </div>
    );
  }
  if (summary === null) {
    return <p role="status">Loading the summary…</p>;
  }
  const currencyLines = summary.by_currency.map((item) => ({ name: item.currency, ...item }));
  const statusLines = summary.by_vendor_status.map((item) => ({ name: item.status, ...item }));
  return (
    <>
      <p className="total">{formatEur(summary.total_spend_eur)}</p>
      <p>{formatCount(summary.invoice_count, "invoice")}</p>
      <SpendTable title="By currency" lines={currencyLines} />
      <SpendTable title="By vendor status" lines={statusLines} />
      <ul className="notes">
        {summary.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </>
  );
}

interface SpendLine {
  name: string;
  invoice_count: number;
  total_eur: number;
}

function SpendTable({ title, lines }: { title: string; lines: SpendLine[] }) {
  return (
    <section>
      <h2>{title}</h2>
      <table>
        <thead>
          <tr>
            <th></th>
            <th className="number">Invoices</th>
            <th className="number">Spend</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => (
            <tr key={line.name}>
              <td>{line.name}</td>
              <td className="number">{line.invoice_count}</td>
              <td className="number">{formatEur(line.total_eur)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
