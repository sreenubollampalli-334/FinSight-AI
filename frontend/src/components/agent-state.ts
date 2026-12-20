import type { ResearchEvent, Status } from "../types";
import { active } from "../utils";
const ends = new Set([
  "node_completed",
  "planning_completed",
  "retrieval_completed",
  "verification_completed",
  "report_completed",
]);
export function agentState(
  events: ResearchEvent[],
  id: string,
  status: Status,
) {
  const matching = events.filter((e) => e.agent_name === id);
  if (!matching.length) return active(status) ? "pending" : "skipped";
  const last = matching.at(-1)!;
  if (last.event_type === "node_failed") return "failed";
  if (last.event_type === "verification_retry") return "retrying";
  if (ends.has(last.event_type)) return "completed";
  if (status === "cancelled") return "cancelled";
  if (!active(status)) return "failed";
  return "running";
}
