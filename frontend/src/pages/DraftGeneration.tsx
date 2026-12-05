import { Field } from "../components";
import type { AIProviderRow } from "../types";

export function connectedDraftProviders(rows: Pick<AIProviderRow, "name" | "connected" | "enabled">[], unavailable: boolean): string[] {
  return unavailable ? [] : rows.filter(row => row.connected && row.enabled).map(row => row.name);
}

export function canSubmitDraftMode(mode: string, providers: string[]): boolean {
  return mode === "local" || (mode === "connectors" && providers.length > 0);
}

/** Setup remains discoverable even before a campaign or draft exists. */
export function DraftProviderSetup() {
  return <p className="muted-copy">Local templates work without a model. To personalise drafts with AI, <a href="#connectors">open Connectors</a> and connect a provider that permits campaign data.</p>;
}

export function DraftGenerationMode({ mode, onChange, connected }: { mode: string; onChange: (value: string) => void; connected: string[] }) {
  return <>
    <Field label="Generation mode"><select value={mode} onChange={(event) => onChange(event.target.value)}>
      <option value="local">Local templates only</option>
      <option value="connectors" disabled={!connected.length}>Connectors ({connected.length} connected)</option>
    </select></Field>
    {connected.length ? <p className="muted-copy">Connected and enabled: {connected.join(", ")}. The server checks the current policy, model and quota before generation.</p> : null}
    {mode === "connectors" && !connected.length ? <p role="alert">AI generation is unavailable. Reload Connectors or explicitly select local templates.</p> : null}
    <p className="muted-copy"><a href="#connectors">Open Connectors</a> to manage this workspace’s providers and data policy. Connected providers must also permit campaign data and have available quota.</p>
    {mode === "connectors" ? <div className="form-note"><strong>Workspace data policy applies.</strong><span>Drafts use the same trust rules, scanner and egress log as other AI actions. Review the results before approval.</span></div> : null}
  </>;
}

export type GenerationResult = {
  generated: number;
  blocked: number;
  /** Owner-edited or approved drafts a bulk regeneration left as they were (D-576). */
  kept?: number;
  /** Queued, sending or sent drafts, never rewritten. */
  in_flight?: number;
  failures: Array<{ error?: string }>;
};
/** The contacts whose drafts are ticked, once each, in list order. A bulk run
 * (none ticked) keeps edited and approved drafts; ticked contacts are
 * regenerated over them, as the owner chose (D-576). */
export function contactsToRegenerate(
  items: ReadonlyArray<{ id: string; campaign_contact_id: string }>,
  selected: ReadonlySet<string>,
): string[] {
  const contacts: string[] = [];
  for (const item of items) {
    if (selected.has(item.id) && !contacts.includes(item.campaign_contact_id)) contacts.push(item.campaign_contact_id);
  }
  return contacts;
}
export function generationOutcome(result: GenerationResult): { tone: "error" | "info" | "success"; message: string } {
  const base = `${result.generated} drafts generated, ${result.blocked} blocked by audit`;
  if (result.failures.length) {
    const error = result.failures.find((failure) => failure.error)?.error;
    return { tone: "error", message: `${base}, ${result.failures.length} failed.${error ? ` ${error}` : " Open Connectors to check access and retry explicitly."}` };
  }
  const kept = result.kept ?? 0;
  const inFlight = result.in_flight ?? 0;
  const notes = [
    kept ? `${kept} edited or approved draft${kept === 1 ? "" : "s"} kept; select their contacts to regenerate them.` : "",
    inFlight ? `${inFlight} queued or sent draft${inFlight === 1 ? "" : "s"} left unchanged.` : "",
  ].filter(Boolean);
  if (notes.length) return { tone: "info", message: `${base}. ${notes.join(" ")}` };
  return { tone: result.blocked ? "info" : "success", message: base };
}

/** "2 blocked" alone left the owner nothing to do: say it was the audit and
 *  where to look. */
export function approvalOutcome(result: { approved: number; blocked: number }): { tone: "info" | "success"; message: string } {
  const approved = `${result.approved} draft(s) approved.`;
  if (!result.blocked) return { tone: "success", message: approved };
  return {
    tone: "info",
    message: `${approved} ${result.blocked} draft(s) not approved: they failed the quality audit. Open each one to see what to fix, save it, then approve again.`,
  };
}
