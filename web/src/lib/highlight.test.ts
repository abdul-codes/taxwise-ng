import { describe, expect, it } from "vitest";
import { findQuote } from "./highlight";
import { formatMoneyInput, sectionLabel, stripMoney } from "./format";

describe("findQuote", () => {
  const text = "A person  shall\npay tax on\tincome. Another Person shall not.";
  it("ignores case and whitespace differences and maps to original indices", () => {
    const m = findQuote(text, "person shall pay TAX on income");
    expect(m).not.toBeNull();
    expect(text.slice(m!.start, m!.end)).toBe("person  shall\npay tax on\tincome");
  });
  it("returns the first match only", () => {
    const m = findQuote(text, "person shall");
    expect(m!.start).toBe(2);
  });
  it("returns null when absent or empty", () => {
    expect(findQuote(text, "nothing like this")).toBeNull();
    expect(findQuote(text, "   ")).toBeNull();
  });
});

describe("money formatting", () => {
  it("adds thousands separators and strips them", () => {
    expect(formatMoneyInput("1234567")).toBe("1,234,567");
    expect(formatMoneyInput("1,234,5678")).toBe("12,345,678");
    expect(formatMoneyInput("12345.678")).toBe("12,345.67");
    expect(formatMoneyInput("abc")).toBe("");
    expect(formatMoneyInput("007")).toBe("7");
    expect(stripMoney("1,234,567.50")).toBe("1234567.50");
  });
});

describe("sectionLabel", () => {
  it("prefixes numbered sections", () => {
    expect(sectionLabel("30")).toBe("Section 30");
    expect(sectionLabel("30A")).toBe("Section 30A");
  });

  it("leaves schedule names alone", () => {
    expect(sectionLabel("Third Schedule")).toBe("Third Schedule");
  });
});
