/**
 * Find the first occurrence of `quote` in `text`, ignoring case and treating any
 * run of whitespace as one space. Returns indices into the ORIGINAL text.
 */
export function findQuote(text: string, quote: string): { start: number; end: number } | null {
  const q = quote.trim().replace(/\s+/g, " ").toLowerCase();
  if (!q) return null;
  let norm = "";
  const map: number[] = [];
  let prevSpace = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text.charAt(i);
    if (/\s/.test(ch)) {
      if (prevSpace) continue;
      norm += " ";
      map.push(i);
      prevSpace = true;
    } else {
      const lower = ch.toLowerCase();
      for (let k = 0; k < lower.length; k++) map.push(i);
      norm += lower;
      prevSpace = false;
    }
  }
  const idx = norm.indexOf(q);
  if (idx === -1) return null;
  const start = map[idx];
  const lastNorm = map[idx + q.length - 1];
  if (start === undefined || lastNorm === undefined) return null;
  return { start, end: lastNorm + 1 };
}
