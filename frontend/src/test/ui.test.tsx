import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import type { Payment, Plan } from "../api/types";
import { DemoBanner, StatusBadge } from "../components/ui";
import { illustrativeMoney, statusLabel, statusTone } from "../lib/format";
import { CompareTable } from "../pages/client/ComparePage";
import { SandboxCheckout } from "../pages/client/PaymentPage";

const plan = (id: number, name: string, rate: string): Plan => ({
  id, code: `P${id}`, name, tier: "SILVER", summary: "s", deductible: 1000, out_of_pocket_max: 5000,
  coinsurance_pct: 20, primary_care_copay: 20, benefits: ["Preventive"], base_monthly_rate: rate, active: true,
  illustrative_note: "Illustrative",
});

const payment = (status: Payment["status"], extra: Partial<Payment> = {}): Payment => ({
  id: "p1", application_id: 1, amount: "250.00", currency: "DEMO-USD", status, sandbox_reference: "sbx_123",
  failure_reason: null, policy_id: null, created_at: new Date().toISOString(), sandbox: true, notice: "", ...extra,
});

describe("formatting", () => {
  it("always labels money as illustrative", () => {
    expect(illustrativeMoney("199.5")).toBe("$199.50 (illustrative)");
  });
  it("gives human-readable status labels and tones", () => {
    expect(statusLabel("INFO_REQUESTED")).toBe("Information requested");
    expect(statusLabel("APPROVED")).toMatch(/demo/i);
    expect(statusTone("FAILED")).toBe("danger");
  });
});

describe("demo safety cues", () => {
  it("shows the demo banner", () => {
    render(<DemoBanner />);
    expect(screen.getByRole("note", { name: /demo notice/i })).toHaveTextContent(/not real insurance/i);
  });

  it("status badge communicates with text, not colour alone", () => {
    render(<StatusBadge status="DECLINED" />);
    expect(screen.getByText(/declined \(demo decision\)/i)).toBeInTheDocument();
  });
});

describe("SandboxCheckout", () => {
  it("is clearly a sandbox and has no card fields", () => {
    render(<MemoryRouter><SandboxCheckout amount="250" payment={null} busy={false} onSimulate={() => {}} onRetryIssuance={() => {}} /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: /sandbox checkout — no real charge/i })).toBeInTheDocument();
    expect(screen.getByText(/never ask for card or bank details/i)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByLabelText(/card/i)).toBeNull();
    expect(screen.getByRole("button", { name: /simulate successful test payment/i })).toBeInTheDocument();
  });

  it("reports simulated outcomes", async () => {
    const onSimulate = vi.fn();
    render(<MemoryRouter><SandboxCheckout amount="250" payment={payment("FAILED", { failure_reason: "Sandbox simulated decline" })} busy={false} onSimulate={onSimulate} onRetryIssuance={() => {}} /></MemoryRouter>);
    expect(screen.getByRole("alert")).toHaveTextContent(/still approved/i);
    await userEvent.click(screen.getByRole("button", { name: /simulate successful/i }));
    expect(onSimulate).toHaveBeenCalledWith("success");
  });

  it("hides pay buttons once succeeded and links to policies", () => {
    render(<MemoryRouter><SandboxCheckout amount="250" payment={payment("SUCCEEDED", { policy_id: 7 })} busy={false} onSimulate={() => {}} onRetryIssuance={() => {}} /></MemoryRouter>);
    expect(screen.queryByRole("button", { name: /simulate/i })).toBeNull();
    expect(screen.getByRole("link", { name: /view my policies/i })).toBeInTheDocument();
  });
});

describe("CompareTable", () => {
  it("renders plans as columns with row headers", () => {
    render(<MemoryRouter><CompareTable plans={[plan(1, "Alpha", "100"), plan(2, "Beta", "200")]} /></MemoryRouter>);
    expect(screen.getByRole("columnheader", { name: "Alpha" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Beta" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Deductible" })).toBeInTheDocument();
    expect(screen.getByText("$200.00 (illustrative)")).toBeInTheDocument();
  });
});
