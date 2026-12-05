import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DraftGenerationMode, generationOutcome, connectedDraftProviders, canSubmitDraftMode, contactsToRegenerate, approvalOutcome } from "./DraftGeneration";

describe("draft generation routing and outcomes", () => {
  it("explains how to connect AI while keeping local templates available", () => {
    const html = renderToStaticMarkup(<DraftGenerationMode mode="local" onChange={() => {}} connected={[]} />);
    expect(html).toContain("Local templates only");
    expect(html).toContain('href="#connectors"');
    expect(html).not.toContain("fallback chain");
  });
  it("shows policy boundaries for connected providers", () => {
    const html = renderToStaticMarkup(<DraftGenerationMode mode="connectors" onChange={() => {}} connected={["First provider", "Second provider"]} />);
    expect(html).toContain("Connectors (2 connected)");
    expect(html).toContain("First provider, Second provider");
    expect(html).toContain("data policy");
    expect(html).not.toContain("Parallel first-success");
  });
  it("never presents a failed batch as success", () => {
    expect(generationOutcome({ generated: 0, blocked: 0, failures: [{ error: "Reference: E-123" }] })).toEqual({
      tone: "error", message: "0 drafts generated, 0 blocked by audit, 1 failed. Reference: E-123"
    });
    expect(generationOutcome({ generated: 2, blocked: 0, failures: [{}] }).tone).toBe("error");
    expect(generationOutcome({ generated: 2, blocked: 1, failures: [] }).tone).toBe("info");
    expect(generationOutcome({ generated: 2, blocked: 0, failures: [] }).tone).toBe("success");
  });
  it("tells the owner which drafts a regeneration left alone (D-576)", () => {
    expect(generationOutcome({ generated: 4, blocked: 0, kept: 2, in_flight: 1, failures: [] })).toEqual({
      tone: "info",
      message: "4 drafts generated, 0 blocked by audit. 2 edited or approved drafts kept; select their contacts to regenerate them. 1 queued or sent draft left unchanged."
    });
    expect(generationOutcome({ generated: 1, blocked: 0, kept: 1, in_flight: 0, failures: [] }).message)
      .toContain("1 edited or approved draft kept");
    expect(generationOutcome({ generated: 2, blocked: 0, kept: 0, in_flight: 0, failures: [] })).toEqual({
      tone: "success", message: "2 drafts generated, 0 blocked by audit"
    });
  });
});


describe("provider availability changes during draft generation", () => {
  const rows = [
    {name: "Ready", connected: true, enabled: true},
    {name: "Disabled", connected: true, enabled: false},
    {name: "Not connected", connected: false, enabled: true}
  ];
  it("lists only connected enabled providers and discards stale inventory", () => {
    expect(connectedDraftProviders(rows, false)).toEqual(["Ready"]);
    expect(connectedDraftProviders(rows, true)).toEqual([]);
  });
  it("never substitutes local generation for an unavailable explicit AI choice", () => {
    expect(canSubmitDraftMode("connectors", [])).toBe(false);
    expect(canSubmitDraftMode("connectors", ["Ready"])).toBe(true);
    expect(canSubmitDraftMode("local", [])).toBe(true);
    expect(canSubmitDraftMode("unexpected", ["Ready"])).toBe(false);
    const html = renderToStaticMarkup(<DraftGenerationMode mode="connectors" onChange={() => {}} connected={[]} />);
    expect(html).toContain("AI generation is unavailable");
    expect(html).toContain("explicitly select local templates");
  });
});


describe("regenerating chosen contacts (D-576)", () => {
  it("sends the contacts of the ticked drafts once each, and nothing when none are ticked", () => {
    const items = [
      { id: "d1", campaign_contact_id: "c1" },
      { id: "d2", campaign_contact_id: "c1" },
      { id: "d3", campaign_contact_id: "c2" },
      { id: "d4", campaign_contact_id: "c3" },
    ];
    expect(contactsToRegenerate(items, new Set(["d1", "d2", "d3"]))).toEqual(["c1", "c2"]);
    expect(contactsToRegenerate(items, new Set())).toEqual([]);
    expect(contactsToRegenerate(items, new Set(["gone"]))).toEqual([]);
  });
  it("says why drafts were not approved and what to do next", () => {
    expect(approvalOutcome({ approved: 3, blocked: 0 })).toEqual({ tone: "success", message: "3 draft(s) approved." });
    const mixed = approvalOutcome({ approved: 1, blocked: 2 });
    expect(mixed.tone).toBe("info");
    expect(mixed.message).toContain("2 draft(s) not approved");
    expect(mixed.message).toContain("quality audit");
    expect(mixed.message).toMatch(/open|fix/i);
  });
});
