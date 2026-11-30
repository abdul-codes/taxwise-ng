import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { TriangleAlert } from "lucide-react";
import { useForm, useWatch } from "react-hook-form";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage, FormDescription } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError, calculateTax } from "@/lib/api";
import { calculatorDefaults, calculatorSchema, type CalculatorFormValues } from "@/lib/calculatorSchema";
import { formatMoneyInput, formatNgn, formatPercent, stripMoney } from "@/lib/format";
import type { CalculateRequest, CalculateResponse } from "@/lib/types";

const MONEY_FIELDS = [
  { name: "pension", label: "Pension contributions (per year)" },
  { name: "nhf", label: "NHF contributions (per year)" },
  { name: "nhis", label: "NHIS contributions (per year)" },
  { name: "annual_rent", label: "Annual rent paid" },
  { name: "other_deductions", label: "Other deductions (per year)" },
] as const;

function toRequest(v: CalculatorFormValues): CalculateRequest {
  const num = (s: string) => stripMoney(s) || "0";
  return {
    annual_income: num(v.annual_income),
    currency: v.currency,
    usd_rate: v.currency === "USD" ? num(v.usd_rate) : null,
    pension: num(v.pension),
    nhf: num(v.nhf),
    nhis: num(v.nhis),
    annual_rent: num(v.annual_rent),
    other_deductions: num(v.other_deductions),
  };
}

export default function CalculatorPage() {
  const form = useForm<CalculatorFormValues>({
    resolver: zodResolver(calculatorSchema),
    defaultValues: calculatorDefaults,
    mode: "onBlur",
  });
  const mutation = useMutation<CalculateResponse, ApiError, CalculateRequest>({ mutationFn: calculateTax });
  const currency = useWatch({ control: form.control, name: "currency" });
  const unit = currency === "USD" ? "US$" : "₦";

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Income tax calculator</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Estimate personal income tax for the 2026 tax year. All amounts are per year.
        </p>
      </div>

      <Form {...form}>
        <form
          noValidate
          className="space-y-4"
          onSubmit={form.handleSubmit((values) => mutation.mutate(toRequest(values)))}
        >
          <FormField
            control={form.control}
            name="currency"
            render={({ field }) => (
              <FormItem>
                <span id="currency-label" className="text-sm font-medium leading-none">
                  Currency
                </span>
                <Tabs
                  value={field.value}
                  onValueChange={(v) => {
                    field.onChange(v);
                    if (v === "NGN") form.clearErrors("usd_rate");
                  }}
                >
                  <TabsList aria-labelledby="currency-label">
                    <TabsTrigger value="NGN">NGN (₦)</TabsTrigger>
                    <TabsTrigger value="USD">USD ($)</TabsTrigger>
                  </TabsList>
                </Tabs>
              </FormItem>
            )}
          />

          {currency === "USD" && (
            <FormField
              control={form.control}
              name="usd_rate"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Exchange rate (₦ per US$1)</FormLabel>
                  <FormControl>
                    <Input
                      inputMode="decimal"
                      autoComplete="off"
                      {...field}
                      onChange={(e) => field.onChange(formatMoneyInput(e.target.value))}
                    />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
          )}

          <FormField
            control={form.control}
            name="annual_income"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Annual income ({unit})</FormLabel>
                <FormControl>
                  <Input
                    inputMode="decimal"
                    autoComplete="off"
                    {...field}
                    onChange={(e) => field.onChange(formatMoneyInput(e.target.value))}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />

          <fieldset className="space-y-4 rounded-lg border p-4">
            <legend className="px-1 text-sm font-semibold">Deductions (optional, {unit})</legend>
            {MONEY_FIELDS.map(({ name, label }) => (
              <FormField
                key={name}
                control={form.control}
                name={name}
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{label}</FormLabel>
                    <FormControl>
                      <Input
                        inputMode="decimal"
                        autoComplete="off"
                        placeholder="0"
                        {...field}
                        onChange={(e) => field.onChange(formatMoneyInput(e.target.value))}
                      />
                    </FormControl>
                    {name === "annual_rent" && (
                      <FormDescription>Rent relief is worked out from this and capped by the rules.</FormDescription>
                    )}
                    <FormMessage />
                  </FormItem>
                )}
              />
            ))}
          </fieldset>

          <Button type="submit" disabled={mutation.isPending} className="w-full sm:w-auto">
            {mutation.isPending ? "Calculating…" : "Calculate tax"}
          </Button>
        </form>
      </Form>

      <div aria-live="polite" aria-busy={mutation.isPending}>
        {mutation.isError && (
          <Alert variant="destructive">
            <TriangleAlert className="h-4 w-4" aria-hidden="true" />
            <AlertTitle>The calculation failed</AlertTitle>
            <AlertDescription>{mutation.error.detail}</AlertDescription>
          </Alert>
        )}
        {mutation.data && <Result data={mutation.data} />}
      </div>
    </div>
  );
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2">
      <dt className="text-sm">{label}</dt>
      <dd className={strong ? "text-lg font-bold" : "font-medium"}>{value}</dd>
    </div>
  );
}

function Result({ data }: { data: CalculateResponse }) {
  return (
    <section aria-label="Result" className="space-y-4">
      {!data.rules_verified && (
        <Alert variant="warning">
          <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Rates not yet verified</AlertTitle>
          <AlertDescription>Tax rates in this calculator have not yet been checked against the Act.</AlertDescription>
        </Alert>
      )}
      <Card>
        <CardHeader>
          <CardTitle>Your estimate for {data.tax_year}</CardTitle>
          <CardDescription>Amounts in naira.</CardDescription>
        </CardHeader>
        <CardContent>
          <dl>
            <Row label="Gross income" value={formatNgn(data.gross_income_ngn)} />
            <Row label="Rent relief" value={formatNgn(data.rent_relief)} />
            <Row label="Total deductions" value={formatNgn(data.total_deductions)} />
            <Row label="Taxable income" value={formatNgn(data.taxable_income)} />
            <Separator className="my-1" />
            <Row strong label="Total tax per year" value={formatNgn(data.total_tax)} />
            <Row label="Tax per month" value={formatNgn(data.monthly_tax)} />
            <Row label="Effective rate" value={formatPercent(data.effective_rate, true)} />
          </dl>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Tax by band</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Band</TableHead>
                <TableHead className="text-right">Rate</TableHead>
                <TableHead className="text-right">Amount in band</TableHead>
                <TableHead className="text-right">Tax</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.bands.map((b) => (
                <TableRow key={b.lower}>
                  <TableCell className="whitespace-nowrap">
                    {b.upper === null ? `Above ${formatNgn(b.lower)}` : `${formatNgn(b.lower)} to ${formatNgn(b.upper)}`}
                  </TableCell>
                  <TableCell className="text-right">{formatPercent(b.rate, true)}</TableCell>
                  <TableCell className="text-right">{formatNgn(b.taxable_amount)}</TableCell>
                  <TableCell className="text-right">{formatNgn(b.tax)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </section>
  );
}
