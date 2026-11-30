import { render, screen } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "./App";
import { makeQueryClient } from "@/lib/queryClient";
import { jsonResponse } from "@/test/utils";

beforeEach(() => vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(jsonResponse({ documents: [] })))));
afterEach(() => vi.unstubAllGlobals());

const cases: [string, RegExp][] = [
  ["/", /ask about nigerian tax law/i],
  ["/calculator", /income tax calculator/i],
  ["/sources", /^sources$/i],
  ["/about", /about taxwise ng/i],
  ["/nope", /page not found/i],
];

describe("routes", () => {
  it.each(cases)("renders %s inside the layout", async (route, heading) => {
    render(
      <QueryClientProvider client={makeQueryClient()}>
        <MemoryRouter initialEntries={[route]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /skip to content/i })).toBeInTheDocument();
    expect(screen.getByText("General information, not professional tax advice.")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
  });
});
