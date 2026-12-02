import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import type { Plan } from "../api/types";

vi.mock("../api/client", () => ({
  api: {
    plans: vi.fn(async (): Promise<Plan[]> => [
      {
        id: 1, code: "BRZ", name: "Bronze Starter", tier: "BRONZE", summary: "A simple option",
        deductible: 3000, out_of_pocket_max: 7000, coinsurance_pct: 30, primary_care_copay: 40,
        benefits: ["Preventive care"], base_monthly_rate: "100.00", active: true, illustrative_note: "Illustrative only",
      },
      {
        id: 2, code: "SLV", name: "Silver Choice", tier: "SILVER", summary: "A balanced option",
        deductible: 1500, out_of_pocket_max: 5000, coinsurance_pct: 20, primary_care_copay: 25,
        benefits: ["Dental visits"], base_monthly_rate: "150.00", active: true, illustrative_note: "Illustrative only",
      },
      {
        id: 3, code: "GLD", name: "Gold Plus", tier: "GOLD", summary: "A broader option",
        deductible: 500, out_of_pocket_max: 3000, coinsurance_pct: 10, primary_care_copay: 10,
        benefits: ["Vision care"], base_monthly_rate: "220.00", active: true, illustrative_note: "Illustrative only",
      },
    ]),
  },
}));

import { PlansPage } from "../pages/client/PlansPage";

function renderPlansPage() {
  return render(<MemoryRouter><PlansPage /></MemoryRouter>);
}

describe("PlansPage", () => {
  it("filters by search and tier, and can clear filters", async () => {
    const user = userEvent.setup();
    renderPlansPage();

    await user.type(await screen.findByRole("searchbox", { name: /search plans/i }), "dental");
    expect(screen.getByRole("heading", { name: "Silver Choice" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Bronze Starter" })).not.toBeInTheDocument();
    expect(screen.getByText("Showing 1 of 3 plans")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: /coverage tier/i }), "GOLD");
    expect(screen.getByText("No plans match those filters")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /clear filters/i }));

    expect(screen.getByRole("heading", { name: "Bronze Starter" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Silver Choice" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Gold Plus" })).toBeInTheDocument();
  });

  it("sorts by price and reveals included benefits", async () => {
    const user = userEvent.setup();
    const { container } = renderPlansPage();
    await screen.findByRole("heading", { name: "Bronze Starter" });

    await user.selectOptions(screen.getByRole("combobox", { name: /sort by/i }), "price-high");
    const cards = Array.from(container.querySelectorAll<HTMLElement>(".plan-grid > li"));
    expect(cards.map((card) => within(card).getByRole("heading", { level: 2 }).textContent)).toEqual([
      "Gold Plus", "Silver Choice", "Bronze Starter",
    ]);

    await user.click(within(cards[0]).getByText("Included benefits (1)"));
    expect(screen.getByText("Vision care")).toBeVisible();
  });
});
