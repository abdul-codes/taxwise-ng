/** Format a digit string with thousands separators, keeping up to 2 decimals. */
export function formatMoneyInput(raw: string): string {
  const cleaned = raw.replace(/[^\d.]/g, "");
  const [intPart = "", ...rest] = cleaned.split(".");
  const dec = rest.join("").slice(0, 2);
  const grouped = intPart.replace(/^0+(?=\d)/, "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return rest.length > 0 ? `${grouped || "0"}.${dec}` : grouped;
}

/** Strip separators so the API receives plain digits. */
export function stripMoney(formatted: string): string {
  return formatted.replace(/,/g, "").replace(/\s/g, "");
}

export function formatNgn(value: string): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return value;
  return new Intl.NumberFormat("en-NG", { style: "currency", currency: "NGN", maximumFractionDigits: 2 }).format(n);
}

export function formatPercent(rate: string, isFraction = false): string {
  const n = Number(rate) * (isFraction ? 100 : 1);
  if (!Number.isFinite(n)) return rate;
  return `${Number(n.toFixed(2))}%`;
}

/** "30" → "Section 30"; schedule names like "Third Schedule" are shown as they are. */
export function sectionLabel(sectionNumber: string): string {
  return /^\d/.test(sectionNumber) ? `Section ${sectionNumber}` : sectionNumber;
}
