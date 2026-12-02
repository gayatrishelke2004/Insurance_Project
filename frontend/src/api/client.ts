import type {
  Application, Claim, Payment, Plan, PlanInput, Policy, PremiumPreview, Quote, RagResponse, RatingFactor, Review, SimulateResult, User,
} from "./types";

type Service = "identity" | "catalog" | "quote" | "application" | "underwriting" | "payment" | "policy" | "claims" | "knowledge";

const TOKEN_KEY = "demo-insurance-token";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const tokenStore = {
  get: (): string | null => {
    try {
      return sessionStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set: (t: string | null) => {
    try {
      if (t) sessionStorage.setItem(TOKEN_KEY, t);
      else sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      /* storage unavailable: token lives for this page only */
    }
  },
};

function detailToMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        const loc = Array.isArray(d?.loc) ? d.loc.filter((x: unknown) => x !== "body").join(".") : "";
        return loc ? `${loc}: ${d.msg}` : d?.msg;
      })
      .join("; ");
  }
  return "Something went wrong";
}

async function request<T>(service: Service, path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(`/svc/${service}/api/v1${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, `Could not reach the ${service} service. Is the demo running?`);
  }
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      message = detailToMessage((await res.json()).detail);
    } catch {
      /* non-JSON error */
    }
    if (res.status === 401) tokenStore.set(null);
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

const post = (body?: unknown, headers?: Record<string, string>): RequestInit => ({
  method: "POST",
  body: body === undefined ? undefined : JSON.stringify(body),
  headers,
});

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("identity", "/auth/login", post({ email, password })),
  register: (body: { email: string; password: string; display_name: string; region: string }) =>
    request<{ access_token: string; user: User }>("identity", "/auth/register", post(body)),
  me: () => request<User>("identity", "/auth/me"),

  plans: (includeInactive = false) => request<Plan[]>("catalog", `/plans${includeInactive ? "?include_inactive=true" : ""}`),
  createPlan: (p: PlanInput) => request<Plan>("catalog", "/plans", post(p)),
  updatePlan: (id: number, p: PlanInput) => request<Plan>("catalog", `/plans/${id}`, { ...post(p), method: "PUT" }),
  retirePlan: (id: number) => request<Plan>("catalog", `/plans/${id}/retire`, post()),

  createQuote: (b: { plan_id: number; age: number; coverage: string; region: string }) => request<Quote>("quote", "/quotes", post(b)),
  getQuote: (id: string) => request<Quote>("quote", `/quotes/${id}`),
  ratingFactors: () => request<RatingFactor[]>("quote", "/rating-factors"),
  updateRatingFactors: (factors: { id: number; factor: string }[]) =>
    request<RatingFactor[]>("quote", "/rating-factors", { ...post({ factors, demo_acknowledged: true }), method: "PUT" }),
  premiumPreview: (b: { age: number; coverage: string; region: string }) => request<PremiumPreview[]>("quote", "/quotes/preview", post(b)),

  applications: () => request<Application[]>("application", "/applications"),
  application: (id: number) => request<Application>("application", `/applications/${id}`),
  submitApplication: (b: {
    quote_id: string; applicant_full_name: string; applicant_date_of_birth: string; contact_email: string; synthetic_data_confirmed: boolean;
  }) => request<Application>("application", "/applications", post(b)),
  respondToInfoRequest: (id: number, message: string) => request<Application>("application", `/applications/${id}/respond`, post({ message })),

  reviews: (appId: number) => request<Review[]>("underwriting", `/reviews/${appId}`),
  startReview: (appId: number) => request<Application>("underwriting", `/reviews/${appId}/start`, post()),
  requestInfo: (appId: number, note: string) => request<Application>("underwriting", `/reviews/${appId}/request-info`, post({ note })),
  recordDecision: (appId: number, decision: "APPROVED" | "DECLINED", note: string) =>
    request<Application>("underwriting", `/reviews/${appId}/decision`, post({ decision, note, demo_acknowledged: true })),

  payments: (applicationId: number) => request<Payment[]>("payment", `/payments?application_id=${applicationId}`),
  startPayment: (applicationId: number, idempotencyKey: string) =>
    request<Payment>("payment", "/payments", post({ application_id: applicationId }, { "Idempotency-Key": idempotencyKey })),
  simulatePayment: (paymentId: string, outcome: "success" | "failure") =>
    request<SimulateResult>("payment", `/payments/${paymentId}/sandbox/simulate`, post({ outcome })),
  retryIssuance: (paymentId: string) => request<{ issuance: string; payment: Payment }>("payment", `/payments/${paymentId}/retry-issuance`, post()),

  policies: () => request<Policy[]>("policy", "/policies"),
  policy: (id: number) => request<Policy>("policy", `/policies/${id}`),

  claims: () => request<Claim[]>("claims", "/claims"),
  claim: (id: number) => request<Claim>("claims", `/claims/${id}`),
  submitClaim: (b: {
    policy_id: number; service_date: string; provider_name: string; description: string; amount_claimed: string; synthetic_data_confirmed: boolean;
  }) => request<Claim>("claims", "/claims", post(b)),
  updateClaimStatus: (id: number, status: string, note: string) => request<Claim>("claims", `/claims/${id}/status`, post({ status, note })),

  askAssistant: (message: string, conversationId?: string) =>
    request<RagResponse>("knowledge", "/assistant/chat", post({ message, conversation_id: conversationId })),
};

export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return `pay-${crypto.randomUUID()}`;
  return `pay-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}
