import { useState } from "react";
import { formatAmount, formatValue } from "../format";
import type { Row, RowType, Value } from "../types";

const FIRST_ROWS = 10;

interface Column {
  key: string;
  title: string;
  isAmount?: boolean;
}

const COLUMNS: Record<RowType, Column[]> = {
  invoice: [
    { key: "invoice_number", title: "Invoice" },
    { key: "invoice_date", title: "Date" },
    { key: "vendor_name", title: "Vendor" },
    { key: "vendor_status", title: "Vendor status" },
    { key: "amount_eur", title: "Amount EUR", isAmount: true },
    { key: "amount", title: "Original amount", isAmount: true },
    { key: "currency", title: "Currency" },
    { key: "po_number", title: "PO" },
    { key: "approved_by", title: "Approved by" },
    { key: "cost_center", title: "Cost center" },
    { key: "country", title: "Country" },
    { key: "category", title: "Category" },
    { key: "description", title: "Description" },
  ],
  vendor: [
    { key: "vendor_id", title: "ID" },
    { key: "vendor_name", title: "Vendor" },
    { key: "country", title: "Country" },
    { key: "category", title: "Category" },
    { key: "vendor_status", title: "Status" },
  ],
  exchange_rate: [
    { key: "amount", title: "Amount", isAmount: true },
    { key: "from_currency", title: "From" },
    { key: "converted_amount", title: "Converted", isAmount: true },
    { key: "to_currency", title: "To" },
    { key: "rate", title: "Rate" },
    { key: "rate_date", title: "Rate date" },
  ],
};

interface RowsTableProps {
  rows: Row[];
  rowType: RowType;
}

/** The first rows, with a button to show them all. */
export function RowsTable({ rows, rowType }: RowsTableProps) {
  const [showAll, setShowAll] = useState(false);
  if (rows.length === 0) {
    return <p>No rows match these filters.</p>;
  }
  const columns = COLUMNS[rowType];
  const visibleRows = showAll ? rows : rows.slice(0, FIRST_ROWS);
  const hasMore = visibleRows.length < rows.length;
  return (
    <>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.key} className={cellClass(column)}>
                  {column.title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((row, index) => (
              <tr key={index}>
                {columns.map((column) => (
                  <td key={column.key} className={cellClass(column)}>
                    {formatCell(column, row[column.key])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {hasMore && <button onClick={() => setShowAll(true)}>Show all {rows.length}</button>}
    </>
  );
}

function cellClass(column: Column): string | undefined {
  return column.isAmount ? "number" : undefined;
}

function formatCell(column: Column, value: Value): string {
  if (column.isAmount && typeof value === "number") {
    return formatAmount(value);
  }
  return formatValue(value);
}
