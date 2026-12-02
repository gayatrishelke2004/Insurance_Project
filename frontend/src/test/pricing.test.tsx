import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { RatingFactor } from "../api/types";

const factors: RatingFactor[] = [
  { id: 1, category: "AGE_BAND", key: "18-29", label: "Age 18–29", factor: "1.000", min_age: 18, max_age: 29, updated_by: null, updated_at: null },
  { id: 2, category: "COVERAGE", key: "FAMILY", label: "Family", factor: "2.600", min_age: null, max_age: null, updated_by: null, updated_at: null },
  { id: 3, category: "REGION", key: "WEST", label: "West", factor: "1.120", min_age: null, max_age: null, updated_by: null, updated_at: null },
];

const updateRatingFactors = vi.fn(async (changes: { id: number; factor: string }[]) =>
  factors.map((f) => ({ ...f, factor: changes.find((c) => c.id === f.id)?.factor ?? f.factor })),
);

vi.mock("../api/client", () => ({
  api: {
    ratingFactors: vi.fn(async () => factors),
    updateRatingFactors: (c: { id: number; factor: string }[]) => updateRatingFactors(c),
    premiumPreview: vi.fn(async () => []),
  },
}));

import { RatingFactorsPanel, validateFactor } from "../pages/staff/PricingPanels";

describe("validateFactor", () => {
  it("accepts sensible values and rejects out-of-range ones", () => {
    expect(validateFactor("1.25")).toBeUndefined();
    expect(validateFactor("0")).toMatch(/between/);
    expect(validateFactor("9")).toMatch(/between/);
    expect(validateFactor("abc")).toMatch(/number/);
    expect(validateFactor("1.2345")).toMatch(/decimal/);
  });
});

describe("RatingFactorsPanel", () => {
  it("is read-only for agents", async () => {
    render(<RatingFactorsPanel canEdit={false} />);
    expect(await screen.findByText("× 1.12")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.getByText(/only admins can change them/i)).toBeInTheDocument();
  });

  it("lets admins change a factor after acknowledging it is illustrative", async () => {
    const user = userEvent.setup();
    render(<RatingFactorsPanel canEdit />);
    const west = await screen.findByRole("textbox", { name: /region factors: west/i });
    await user.clear(west);
    await user.type(west, "1.3");
    const save = screen.getByRole("button", { name: /save 1 change/i });
    expect(save).toBeDisabled(); // acknowledgement required
    await user.click(screen.getByRole("checkbox", { name: /illustrative test values/i }));
    await user.click(save);
    await waitFor(() => expect(updateRatingFactors).toHaveBeenCalledWith([{ id: 3, factor: "1.3" }]));
    expect(await screen.findByText(/factors saved/i)).toBeInTheDocument();
  });

  it("blocks saving invalid values", async () => {
    const user = userEvent.setup();
    render(<RatingFactorsPanel canEdit />);
    const fam = await screen.findByRole("textbox", { name: /coverage factors: family/i });
    await user.clear(fam);
    await user.type(fam, "12");
    expect(screen.getByText(/must be between/i)).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /illustrative test values/i }));
    expect(screen.getByRole("button", { name: /save 1 change/i })).toBeDisabled();
  });
});
