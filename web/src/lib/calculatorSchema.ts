import { z } from "zod";
import { stripMoney } from "./format";

const MONEY_RE = /^\d+(\.\d+)?$/;

const money = (label: string, required: boolean) =>
  z.string().superRefine((val, ctx) => {
    const v = stripMoney(val);
    if (v === "") {
      if (required) ctx.addIssue({ code: "custom", message: `${label} is required.` });
      return;
    }
    if (!MONEY_RE.test(v)) {
      ctx.addIssue({ code: "custom", message: `${label} must be a number that is zero or more.` });
    }
  });

export const calculatorSchema = z
  .object({
    annual_income: money("Annual income", true),
    currency: z.enum(["NGN", "USD"]),
    usd_rate: z.string(),
    pension: money("Pension", false),
    nhf: money("NHF", false),
    nhis: money("NHIS", false),
    annual_rent: money("Annual rent", false),
    other_deductions: money("Other deductions", false),
  })
  .superRefine((val, ctx) => {
    if (val.currency !== "USD") return;
    const r = stripMoney(val.usd_rate);
    if (r === "") {
      ctx.addIssue({ code: "custom", path: ["usd_rate"], message: "Enter the exchange rate (naira per US dollar)." });
    } else if (!MONEY_RE.test(r) || Number(r) <= 0) {
      ctx.addIssue({ code: "custom", path: ["usd_rate"], message: "The exchange rate must be more than zero." });
    }
  });

export type CalculatorFormValues = z.infer<typeof calculatorSchema>;

export const calculatorDefaults: CalculatorFormValues = {
  annual_income: "",
  currency: "NGN",
  usd_rate: "",
  pension: "",
  nhf: "",
  nhis: "",
  annual_rent: "",
  other_deductions: "",
};
