import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, renderAt } from "@/test/utils";
import SourcesPage from "./SourcesPage";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const doc = {
  short_name: "nta-2025",
  act_name: "Nigeria Tax Act 2025",
  year: 2025,
  effective_date: "2026-01-01",
  source_version: "Gazette No. 117, 2025",
  sections: [
    { section_key: "nta-2025-s30", section_number: "30", section_title: "Eligible deductions", part: null, chapter: null },
    { section_key: "nta-2025-s31", section_number: "31", section_title: null, part: "PART II", chapter: null },
  ],
};

describe("SourcesPage", () => {
  it("shows a skeleton while loading", () => {
    fetchMock.mockReturnValue(new Promise(() => {}));
    renderAt(<SourcesPage />);
    expect(screen.getByRole("status", { name: /loading sources/i })).toBeInTheDocument();
  });

  it("lists documents with version and date, and filters sections", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValue(jsonResponse({ documents: [doc] }));
    renderAt(<SourcesPage />);
    expect(await screen.findByRole("heading", { name: "Nigeria Tax Act 2025" })).toBeInTheDocument();
    expect(screen.getByText(/Gazette No. 117, 2025/)).toBeInTheDocument();
    expect(screen.getByText(/2026-01-01/)).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(2);
    await user.type(screen.getByLabelText(/filter sections/i), "eligible");
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.getByRole("link", { name: /eligible deductions/i })).toHaveAttribute("href", "/sources/nta-2025-s30");
    await user.clear(screen.getByLabelText(/filter sections/i));
    await user.type(screen.getByLabelText(/filter sections/i), "zzz");
    expect(screen.getByText(/no sections match/i)).toBeInTheDocument();
  });

  it("shows the empty state", async () => {
    fetchMock.mockResolvedValue(jsonResponse({ documents: [] }));
    renderAt(<SourcesPage />);
    expect(await screen.findByText("No Acts have been loaded yet.")).toBeInTheDocument();
  });

  it("shows an error with retry", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Database down" }, 503));
    renderAt(<SourcesPage />);
    expect(await screen.findByText("Database down")).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(jsonResponse({ documents: [doc] }));
    await user.click(screen.getByRole("button", { name: /try again/i }));
    expect(await screen.findByRole("heading", { name: "Nigeria Tax Act 2025" })).toBeInTheDocument();
  });
});
