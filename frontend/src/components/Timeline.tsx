import {
  BrainCircuit,
  Search,
  Database,
  Calculator,
  ShieldCheck,
  FileText,
  Check,
  LoaderCircle,
  Minus,
  X,
  RotateCw,
} from "lucide-react";
import type { ResearchEvent, Status } from "../types";
import { active, labels } from "../utils";
import { Panel } from "./Common";
const agents = [
  { id: "supervisor", name: "Supervisor / Planner", icon: BrainCircuit },
  { id: "research", name: "Research Agent", icon: Search },
  { id: "retrieval", name: "Retrieval Agent", icon: Database },
  { id: "financial", name: "Financial Analysis", icon: Calculator },
  { id: "verification", name: "Verification Agent", icon: ShieldCheck },
  { id: "report", name: "Report Generation", icon: FileText },
];
const starts = new Set([
  "node_started",
  "planning_started",
  "research_started_agent",
  "retrieval_started",
  "financial_analysis_started",
  "verification_started",
  "report_generation_started",
]);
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
  return starts.has(last.event_type) ? "running" : "running";
}
export function Timeline({
  events,
  status,
  connection,
}: {
  events: ResearchEvent[];
  status: Status;
  connection: string;
}) {
  const stats = events.filter((e) => e.statistics).at(-1)?.statistics;
  return (
    <Panel
      title="Agent execution"
      description={
        connection === "live"
          ? "Live progress"
          : connection === "reconnecting"
            ? "Reconnecting to event stream"
            : connection === "polling"
              ? "Polling persisted events"
              : "Persisted operational events"
      }
      className="timeline"
    >
      <div className="timeline-list">
        {agents.map((agent) => {
          const state = agentState(events, agent.id, status);
          const event = events.filter((e) => e.agent_name === agent.id).at(-1);
          const Indicator =
            state === "completed"
              ? Check
              : state === "running"
                ? LoaderCircle
                : state === "retrying"
                  ? RotateCw
                  : state === "failed" || state === "cancelled"
                    ? X
                    : Minus;
          return (
            <div className={"agent agent-" + state} key={agent.id}>
              <div className="agent-icon">
                <agent.icon size={19} />
              </div>
              <div className="agent-detail">
                <strong>{agent.name}</strong>
                <small>
                  {labels(state)}
                  {event?.duration_ms != null
                    ? " · " + (event.duration_ms / 1000).toFixed(1) + "s"
                    : ""}
                </small>
              </div>
              <Indicator
                className={state === "running" ? "spin" : ""}
                size={15}
              />
            </div>
          );
        })}
      </div>
      {stats && (
        <div className="timeline-stats">
          <span>
            Evidence <b>{stats.evidence_count}</b>
          </span>
          <span>
            Tool calls <b>{stats.tool_call_count}</b>
          </span>
          <span>
            Retries <b>{stats.retry_count}</b>
          </span>
          <span>
            Supported <b>{stats.supported_claim_count}</b>
          </span>
          <span>
            Rejected <b>{stats.rejected_claim_count}</b>
          </span>
        </div>
      )}
      {events.length > 0 && (
        <details className="event-log">
          <summary>Event log ({events.length})</summary>
          {events.map((event) => (
            <div key={event.sequence}>
              <small>
                {new Date(event.timestamp).toLocaleTimeString()} ·{" "}
                {event.agent_name || "Workflow"}
              </small>
              <span>{event.message || labels(event.event_type)}</span>
            </div>
          ))}
        </details>
      )}
    </Panel>
  );
}
