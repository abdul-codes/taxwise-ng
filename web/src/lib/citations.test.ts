import { describe, expect, it } from "vitest";
import { groupBySection } from "./citations";

const act = "Nigeria Tax Administration Act 2025";

describe("groupBySection", () => {
  it("merges quotes from the same section in first-cited order", () => {
    const groups = groupBySection([
      { act, section: "100", quote: "first", section_key: "ntaa-2025-s100" },
      { act, section: "61", quote: "other", section_key: "ntaa-2025-s61" },
      { act, section: "100", quote: "second", section_key: "ntaa-2025-s100" },
    ]);
    expect(groups.map((g) => g.section_key)).toEqual(["ntaa-2025-s100", "ntaa-2025-s61"]);
    expect(groups[0]?.quotes).toEqual(["first", "second"]);
  });

  it("returns nothing for no citations", () => {
    expect(groupBySection([])).toEqual([]);
  });
});
