import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, renderAt } from "@/test/utils";
import SectionDetailPage from "./SectionDetailPage";

const fetchMock = vi.fn();
const scroll = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  scroll.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  Element.prototype.scrollIntoView = scroll;
});
afterEach(() => vi.unstubAllGlobals());

const section = {
  section_key: "nta-2025-s30",
  short_name: "nta-2025",
  act_name: "Nigeria Tax Act 2025",
  source_version: "Gazette No. 117, 2025",
  section_number: "30",
  section_title: "Eligible deductions",
  part: null,
  chapter: null,
  page_start: 41,
  page_end: 42,
  content: "(1) A person may deduct rent paid\nfor their  main residence.\n(2) Nothing else applies.",
};

const path = "/sources/:sectionKey";

describe("SectionDetailPage", () => {
  it("renders the section with act, version and pages", async () => {
    fetchMock.mockResolvedValue(jsonResponse(section));
    renderAt(<SectionDetailPage />, { path, route: "/sources/nta-2025-s30" });
    expect(await screen.findByRole("heading", { name: /section 30: eligible deductions/i })).toBeInTheDocument();
    expect(screen.getByText(/Gazette No. 117/)).toBeInTheDocument();
    expect(screen.getByText("Pages 41-42")).toBeInTheDocument();
    expect(screen.queryByTestId("quote-highlight")).not.toBeInTheDocument();
    expect(fetchMock.mock.calls[0]![0]).toBe("/api/sections/nta-2025-s30");
  });

  it("highlights the first match of the quote, normalising case and whitespace, and scrolls to it", async () => {
    fetchMock.mockResolvedValue(jsonResponse(section));
    renderAt(<SectionDetailPage />, {
      path,
      route: "/sources/nta-2025-s30?q=" + encodeURIComponent("MAY deduct rent paid for their main residence"),
    });
    const mark = await screen.findByTestId("quote-highlight");
    expect(mark.textContent).toBe("may deduct rent paid\nfor their  main residence");
    expect(scroll).toHaveBeenCalled();
  });

  it("says so when the quote cannot be found", async () => {
    fetchMock.mockResolvedValue(jsonResponse(section));
    renderAt(<SectionDetailPage />, { path, route: "/sources/nta-2025-s30?q=nonexistent+words" });
    expect(await screen.findByText(/could not be located/i)).toBeInTheDocument();
    expect(screen.queryByTestId("quote-highlight")).not.toBeInTheDocument();
  });

  it("shows a 404 state", async () => {
    fetchMock.mockResolvedValue(jsonResponse({ detail: "Section not found" }, 404));
    renderAt(<SectionDetailPage />, { path, route: "/sources/nope" });
    expect(await screen.findByText("Section not found")).toBeInTheDocument();
  });
});
