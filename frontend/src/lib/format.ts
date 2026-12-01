const statusLabels: Record<string, string> = {
  SUBMITTED: "Submitted",
  UNDER_REVIEW: "Under review",
  INFO_REQUESTED: "Information requested",
  APPROVED: "Approved (demo decision)",
  DECLINED: "Declined (demo decision)",
  ISSUED: "Policy issued",
  PENDING: "Awaiting sandbox checkout",
  SUCCEEDED: "Sandbox payment succeeded",
  FAILED: "Sandbox payment failed",
  ACTIVE: "Active (demo)",
  IN_REVIEW: "In review",
  APPROVED_DEMO: "Approved (demo)",
  DENIED_DEMO: "Denied (demo)",
};

export function statusLabel(status: string): string {
  return statusLabels[status] ?? status.replace(/_/g, " ").toLowerCase();
}

export type Tone = "neutral" | "info" | "warning" | "success" | "danger";

export function statusTone(status: string): Tone {
  if (["APPROVED", "ISSUED", "SUCCEEDED", "ACTIVE", "APPROVED_DEMO"].includes(status)) return "success";
  if (["DECLINED", "FAILED", "DENIED_DEMO"].includes(status)) return "danger";
  if (["INFO_REQUESTED", "PENDING"].includes(status)) return "warning";
  if (["UNDER_REVIEW", "IN_REVIEW"].includes(status)) return "info";
  return "neutral";
}

/** Every price shown in the app is illustrative; the label travels with the number. */
export function illustrativeMoney(amount: string | number): string {
  const n = typeof amount === "string" ? Number(amount) : amount;
  const formatted = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(n);
  return `${formatted} (illustrative)`;
}

export function plainMoney(amount: string | number): string {
  const n = typeof amount === "string" ? Number(amount) : amount;
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);
}

export function formatDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });
}

export const COVERAGE_LABELS: Record<string, string> = {
  INDIVIDUAL: "Just me",
  INDIVIDUAL_PLUS_SPOUSE: "Me + partner",
  FAMILY: "Family",
};

export const REGIONS = ["NORTH", "SOUTH", "EAST", "WEST"] as const;
