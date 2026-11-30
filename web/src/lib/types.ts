export type Confidence = "high" | "medium" | "low";

export interface Citation {
  act: string;
  section: string;
  quote: string;
  section_key: string;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  confidence: Confidence;
  query_id: number;
}

export interface SectionSummary {
  section_key: string;
  section_number: string;
  section_title: string | null;
  part: string | null;
  chapter: string | null;
}

export interface SourceDocument {
  short_name: string;
  act_name: string;
  year: number;
  effective_date: string | null;
  source_version: string;
  sections: SectionSummary[];
}

export interface SourcesResponse {
  documents: SourceDocument[];
}

export interface SectionDetail {
  section_key: string;
  short_name: string;
  act_name: string;
  source_version: string;
  section_number: string;
  section_title: string | null;
  part: string | null;
  chapter: string | null;
  page_start: number | null;
  page_end: number | null;
  content: string;
}

export interface CalculateRequest {
  annual_income: string;
  currency: "NGN" | "USD";
  usd_rate: string | null;
  pension: string;
  nhf: string;
  nhis: string;
  annual_rent: string;
  other_deductions: string;
}

export interface TaxBand {
  lower: string;
  upper: string | null;
  rate: string;
  taxable_amount: string;
  tax: string;
}

export interface CalculateResponse {
  gross_income_ngn: string;
  rent_relief: string;
  total_deductions: string;
  taxable_income: string;
  bands: TaxBand[];
  total_tax: string;
  effective_rate: string;
  monthly_tax: string;
  rules_verified: boolean;
  tax_year: number;
}
