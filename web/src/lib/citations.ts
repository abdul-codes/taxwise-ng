import type { Citation } from "@/lib/types";

export interface CitedSection {
  section_key: string;
  act: string;
  section: string;
  quotes: string[];
}

/** One entry per section, in first-cited order, so repeated sections don't show as duplicate rows. */
export function groupBySection(citations: Citation[]): CitedSection[] {
  const groups = new Map<string, CitedSection>();
  for (const c of citations) {
    const group = groups.get(c.section_key);
    if (group) {
      group.quotes.push(c.quote);
    } else {
      groups.set(c.section_key, { section_key: c.section_key, act: c.act, section: c.section, quotes: [c.quote] });
    }
  }
  return [...groups.values()];
}
