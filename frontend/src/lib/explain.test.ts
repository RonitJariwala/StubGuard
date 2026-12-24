import { describe, expect, it } from "vitest";
import { explain } from "./explain";

describe("explain", () => {
  it("explains a specific check", () => {
    expect(explain({ check_id: "statutory.social_security_rate", category: "statutory" })).toContain("6.2%");
  });

  it("falls back to the category, then to nothing", () => {
    expect(explain({ check_id: "statutory.something_new", category: "statutory" })).toBeTruthy();
    expect(explain({ check_id: "unknown.check", category: "unknown" })).toBeNull();
  });

  it("explains cross-document findings", () => {
    expect(explain({ check_id: "crosscheck", category: "crossdoc" })).toContain("either could be the altered one");
  });
});
