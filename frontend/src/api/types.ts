export type Role = "client" | "agent" | "admin";

export interface User {
  id: number;
  email: string;
  role: Role;
  region: string | null;
  display_name: string;
}

export interface Plan {
  id: number;
  code: string;
  name: string;
  tier: "BRONZE" | "SILVER" | "GOLD";
  summary: string;
  deductible: number;
  out_of_pocket_max: number;
  coinsurance_pct: number;
  primary_care_copay: number;
  benefits: string[];
  base_monthly_rate: string;
  active: boolean;
  illustrative_note: string;
}

export type PlanInput = Omit<Plan, "id" | "active" | "illustrative_note">;

export interface Quote {
  id: string;
  plan_id: number;
  plan_name: string;
  age: number;
  coverage: string;
  region: string;
  monthly_premium: string;
  currency: string;
  breakdown: Record<string, string>;
  expires_at: string;
  expired: boolean;
  illustrative: boolean;
  disclaimer: string;
}

export type ApplicationStatus = "SUBMITTED" | "UNDER_REVIEW" | "INFO_REQUESTED" | "APPROVED" | "DECLINED" | "ISSUED";

export interface HistoryEntry {
  from: string | null;
  to: string;
  actor: string;
  note: string | null;
  at: string;
}

export interface Application {
  id: number;
  owner_id: number;
  quote_id: string;
  plan_id: number;
  plan_name: string;
  coverage: string;
  monthly_premium: string;
  region: string;
  applicant_full_name: string;
  applicant_date_of_birth: string;
  contact_email: string;
  status: ApplicationStatus;
  history: HistoryEntry[];
  messages: { id: number; kind: string; author: string; body: string; created_at: string }[];
  created_at: string;
  updated_at: string;
}

export interface Review {
  id: number;
  application_id: number;
  reviewer_name: string;
  action: string;
  note: string | null;
  created_at: string;
}

export interface Payment {
  id: string;
  application_id: number;
  amount: string;
  currency: string;
  status: "PENDING" | "SUCCEEDED" | "FAILED";
  sandbox_reference: string;
  failure_reason: string | null;
  policy_id: number | null;
  created_at: string;
  sandbox: boolean;
  notice: string;
}

export interface SimulateResult {
  result: string;
  issuance?: string;
  payment: Payment;
}

export interface Policy {
  id: number;
  policy_number: string;
  application_id: number;
  plan_name: string;
  coverage: string;
  insured_name: string;
  monthly_premium: string;
  status: string;
  region: string;
  effective_date: string;
  end_date: string;
  notice: string;
}

export type ClaimStatus = "SUBMITTED" | "IN_REVIEW" | "INFO_REQUESTED" | "APPROVED_DEMO" | "DENIED_DEMO";

export interface Claim {
  id: number;
  claim_number: string | null;
  policy_id: number;
  policy_number: string;
  region: string;
  service_date: string;
  provider_name: string;
  description: string;
  amount_claimed: string;
  status: ClaimStatus;
  history: HistoryEntry[];
  created_at: string;
}

export interface RatingFactor {
  id: number;
  category: "AGE_BAND" | "COVERAGE" | "REGION";
  key: string;
  label: string;
  factor: string;
  min_age: number | null;
  max_age: number | null;
  updated_by: string | null;
  updated_at: string | null;
}

export interface PremiumPreview {
  plan_id: number;
  plan_name: string;
  age: number;
  coverage: string;
  region: string;
  monthly_premium: string;
  annual_premium: string;
  breakdown: Record<string, string>;
  illustrative: boolean;
  disclaimer: string;
}

export interface RagCitation {
  source: string;
  category: string;
  text: string;
  source_url?: string;
}

export interface RagResponse {
  answer: string;
  citations: RagCitation[];
  mode: string;
  disclaimer: string;
}
