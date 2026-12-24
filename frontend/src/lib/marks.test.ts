import { describe, expect, it } from "vitest";
import type { Reason } from "../types";
import { groupMarks, rows } from "./marks";

const reason = (n: number, status: Reason["status"], boxes: Reason["boxes"]): Reason =>
  ({ n, check_id: "x", category: "math", status, message: "", boxes });

describe("groupMarks", () => {
  it("merges reasons that point at the same spot, keeping the strongest status", () => {
    const spots = groupMarks([reason(2, "warn", [[10, 10, 50, 20]]), reason(1, "fail", [[11, 10, 50, 21]])]);
    expect(spots).toHaveLength(1);
    expect(spots[0].ns).toEqual([1, 2]);
    expect(spots[0].status).toBe("fail");
  });

  it("keeps separate spots apart", () => {
    expect(groupMarks([reason(1, "fail", [[0, 0, 10, 10], [100, 100, 110, 110]])])).toHaveLength(2);
  });
});

describe("rows", () => {
  it("joins boxes on the same line and limits how many rows come back", () => {
    const out = rows([[300, 100, 340, 110], [10, 101, 50, 111], [10, 300, 50, 310], [10, 500, 50, 510]], 2);
    expect(out).toEqual([[10, 100, 340, 111], [10, 300, 50, 310]]);
  });
});
