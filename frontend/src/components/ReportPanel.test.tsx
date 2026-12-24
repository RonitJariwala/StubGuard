import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { payStub } from "../test/fixtures";
import ReportPanel from "./ReportPanel";

const panel = (onPick = vi.fn()) =>
  render(<ReportPanel doc={payStub()} active={null} onHover={() => {}} onPick={onPick} focus={null} onStep={() => {}} />);

describe("ReportPanel", () => {
  it("shows the verdict and separates strong evidence from weak signals", () => {
    panel();
    expect(screen.getByRole("heading", { name: "Strong signs this document was altered" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Strong evidence" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Weak signals" })).toBeTruthy();
  });

  it("explains a reason without selecting it", () => {
    const onPick = vi.fn();
    panel(onPick);
    fireEvent.click(screen.getAllByText("Why this matters")[0]);
    expect(screen.getByText(/Net pay is always gross pay minus deductions/)).toBeTruthy();
    expect(onPick).not.toHaveBeenCalled();
  });

  it("selects a reason when it's clicked", () => {
    const onPick = vi.fn();
    panel(onPick);
    fireEvent.click(screen.getByText(/but net pay shows \$3,286.59/));
    expect(onPick).toHaveBeenCalledWith(1);
  });

  it("lists every check on its own tab", () => {
    panel();
    fireEvent.click(screen.getByRole("tab", { name: /All checks/ }));
    expect(screen.getByText("No state tax in TX")).toBeTruthy();
  });
});
