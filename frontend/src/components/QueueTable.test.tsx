import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Row } from "../hooks/useBatchQueue";
import { payStub } from "../test/fixtures";
import QueueTable from "./QueueTable";

const row = (key: string, extra: Partial<Row>): Row => ({
  key, name: `${key}.pdf`, source: { name: `${key}.pdf` }, status: "done", doc: payStub(),
  risk: 90, band: "high", reason: "Net pay doesn't balance", kind: "Pay stub", ...extra,
});

describe("QueueTable", () => {
  it("opens a checked document and sorts by column", () => {
    const onOpen = vi.fn();
    const onSort = vi.fn();
    render(<QueueTable rows={[row("a", {}), row("b", { status: "checking", doc: undefined, risk: null, band: null, reason: "" })]}
                       cursor={null} sort={{ key: "risk", dir: -1 }} onSort={onSort} onOpen={onOpen} />);
    fireEvent.click(screen.getByText("Net pay doesn't balance"));
    expect(onOpen).toHaveBeenCalledWith("a");
    expect(screen.getByText("Checking")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Document/ }));
    expect(onSort).toHaveBeenCalledWith("name");
  });

  it("says when nothing matches the filter", () => {
    render(<QueueTable rows={[]} cursor={null} sort={{ key: "risk", dir: -1 }} onSort={() => {}} onOpen={() => {}} />);
    expect(screen.getByText("No documents match this filter.")).toBeTruthy();
  });
});
