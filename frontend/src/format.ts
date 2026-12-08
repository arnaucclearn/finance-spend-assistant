import type { Value } from "./types";

const AMOUNT_FORMAT = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function formatAmount(amount: number): string {
  return AMOUNT_FORMAT.format(amount);
}

export function formatEur(amount: number): string {
  return `EUR ${formatAmount(amount)}`;
}

export function formatValue(value: Value): string {
  if (value === null) {
    return "—";
  }
  return String(value);
}

/** "vendor_status" -> "vendor status" */
export function formatName(name: string): string {
  return name.replaceAll("_", " ");
}

/** 1 invoice, 2 invoices */
export function formatCount(count: number, name: string): string {
  if (count === 1) {
    return `1 ${name}`;
  }
  return `${count} ${name}s`;
}
