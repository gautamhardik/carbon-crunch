/** Receipts filed in this visit. Nothing is stored after the page is closed. */
import type { Receipt } from "./api";

export interface Filed {
  id: string;
  sha: string;
  store: string;
  date: string;
  currency: string;
  /** In hundredths, so sums are exact. */
  cents: number;
  /** A person looked at it because the reader asked for that. */
  checked: boolean;
  /** A person changed at least one value. */
  corrected: boolean;
  receipt: Receipt;
}

export const filed: Filed[] = [];
export let exported = true;
export const markExported = () => void (exported = true);

export function file(entry: Filed): void {
  filed.push(entry);
  exported = false;
}

export function remove(id: string): void {
  const at = filed.findIndex((f) => f.id === id);
  if (at >= 0) filed.splice(at, 1);
}

export const findDuplicate = (sha: string) => filed.find((f) => f.sha === sha);
export const money = (cents: number) => (cents / 100).toFixed(2);

export function parseMoney(text: string): number | null {
  const clean = text.trim().replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null;
  const [whole = "0", part = ""] = clean.split(".");
  return Number(whole) * 100 + Number(part.padEnd(2, "0"));
}

export interface CurrencyTotal {
  currency: string;
  cents: number;
  count: number;
  stores: { store: string; cents: number; count: number }[];
}

/** One block per currency. Different currencies are never added together. */
export function totals(): CurrencyTotal[] {
  const groups = new Map<string, CurrencyTotal>();
  for (const f of filed) {
    let group = groups.get(f.currency);
    if (!group) groups.set(f.currency, (group = { currency: f.currency, cents: 0, count: 0, stores: [] }));
    group.cents += f.cents;
    group.count += 1;
    const key = (s: string) => s.toLocaleLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
    let store = group.stores.find((s) => key(s.store) === key(f.store));
    if (!store) group.stores.push((store = { store: f.store, cents: 0, count: 0 }));
    store.cents += f.cents;
    store.count += 1;
  }
  for (const group of groups.values()) group.stores.sort((a, b) => b.cents - a.cents);
  return [...groups.values()].sort((a, b) => a.currency.localeCompare(b.currency));
}

/** Spreadsheets run cells that start with these characters as formulas. */
const cell = (value: string) => {
  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return /[",\n\r]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
};

export function toCsv(): string {
  const rows = filed.map((f) => [f.date, f.store, f.currency, money(f.cents), f.checked ? "yes" : "no", f.corrected ? "yes" : "no", f.receipt.receipt_id]);
  return [["date", "store", "currency", "total", "checked by a person", "corrected", "file"], ...rows]
    .map((row) => row.map(cell).join(","))
    .join("\r\n");
}

export function toJson(): string {
  const receipts = filed.map((f) => ({
    file: f.receipt.receipt_id,
    source_sha256: f.sha,
    store: f.store,
    date: f.date,
    currency: f.currency,
    total: f.cents / 100,
    checked: f.checked,
    corrected: f.corrected,
    items: f.receipt.items.map(({ name, price }) => ({ name, price })),
    evidence: f.receipt.total_amount.evidence,
  }));
  const spend = totals().map((t) => ({ currency: t.currency, total: t.cents / 100, receipts: t.count }));
  return JSON.stringify({ spend, receipts }, null, 2);
}
