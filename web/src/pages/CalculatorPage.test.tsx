import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { calculatorDefaults, calculatorSchema } from "@/lib/calculatorSchema";
import { jsonResponse, renderAt } from "@/test/utils";
import CalculatorPage from "./CalculatorPage";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const bands = [
  { lower: "0.00", upper: "800000.00", rate: "0.00", taxable_amount: "800000.00", tax: "0.00" },
  { lower: "800000.00", upper: "3000000.00", rate: "0.15", taxable_amount: "2200000.00", tax: "330000.00" },
  { lower: "3000000.00", upper: null, rate: "0.25", taxable_amount: "100000.00", tax: "25000.00" },
];
const result = {
  gross_income_ngn: "6000000.00",
  rent_relief: "240000.00",
  total_deductions: "720000.00",
  taxable_income: "5280000.00",
  bands,
  total_tax: "740400.00",
  effective_rate: "0.123400",
  monthly_tax: "61700.00",
  rules_verified: false,
  tax_year: 2026,
};

describe("CalculatorPage", () => {
  it("requires income and shows no usd_rate field for NGN", async () => {
    const user = userEvent.setup();
    renderAt(<CalculatorPage />);
    expect(screen.queryByLabelText(/exchange rate/i)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /calculate tax/i }));
    expect(await screen.findByText(/annual income is required/i)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not accept a minus sign, and the schema rejects negatives", async () => {
    const user = userEvent.setup();
    renderAt(<CalculatorPage />);
    const pension = screen.getByLabelText(/pension/i);
    await user.type(pension, "-5");
    expect(pension).toHaveValue("5");
    const base = { ...calculatorDefaults, annual_income: "100" };
    expect(calculatorSchema.safeParse(base).success).toBe(true);
    expect(calculatorSchema.safeParse({ ...base, pension: "-5" }).success).toBe(false);
    expect(calculatorSchema.safeParse({ ...base, currency: "USD", usd_rate: "0" }).success).toBe(false);
    expect(calculatorSchema.safeParse({ ...base, currency: "NGN", usd_rate: "" }).success).toBe(true);
  });

  it("formats with separators while typing but sends plain digits", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(jsonResponse(result));
    renderAt(<CalculatorPage />);
    const income = screen.getByLabelText(/^annual income/i);
    await user.type(income, "6000000");
    expect(income).toHaveValue("6,000,000");
    await user.type(screen.getByLabelText(/annual rent/i), "1200000");
    await user.click(screen.getByRole("button", { name: /calculate tax/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/calculate");
    expect(JSON.parse(init.body)).toEqual({
      annual_income: "6000000",
      currency: "NGN",
      usd_rate: null,
      pension: "0",
      nhf: "0",
      nhis: "0",
      annual_rent: "1200000",
      other_deductions: "0",
    });
  });

  it("renders summary, all bands and the unverified notice", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(jsonResponse(result));
    renderAt(<CalculatorPage />);
    await user.type(screen.getByLabelText(/^annual income/i), "6000000");
    await user.click(screen.getByRole("button", { name: /calculate tax/i }));
    expect(await screen.findByText(/have not yet been checked against the act/i)).toBeInTheDocument();
    expect(screen.getByText("12.34%")).toBeInTheDocument();
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(1 + bands.length);
    expect(within(table).getByText("15%")).toBeInTheDocument();
    expect(within(table).getByText(/^Above/)).toBeInTheDocument();
  });

  it("hides the notice when rules are verified", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(jsonResponse({ ...result, rules_verified: true }));
    renderAt(<CalculatorPage />);
    await user.type(screen.getByLabelText(/^annual income/i), "6000000");
    await user.click(screen.getByRole("button", { name: /calculate tax/i }));
    await screen.findByRole("table");
    expect(screen.queryByText(/not yet been checked/i)).not.toBeInTheDocument();
  });

  it("requires a rate for USD and sends it", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(jsonResponse(result));
    renderAt(<CalculatorPage />);
    await user.click(screen.getByRole("tab", { name: /usd/i }));
    await user.type(screen.getByLabelText(/^annual income/i), "5000");
    await user.click(screen.getByRole("button", { name: /calculate tax/i }));
    expect(await screen.findByText(/enter the exchange rate/i)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText(/exchange rate/i), "1,500");
    await user.click(screen.getByRole("button", { name: /calculate tax/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0]![1].body)).toMatchObject({ currency: "USD", usd_rate: "1500", annual_income: "5000" });
  });

  it("shows API errors", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Bad input" }, 422));
    renderAt(<CalculatorPage />);
    await user.type(screen.getByLabelText(/^annual income/i), "1");
    await user.click(screen.getByRole("button", { name: /calculate tax/i }));
    expect(await screen.findByText("Bad input")).toBeInTheDocument();
  });
});
