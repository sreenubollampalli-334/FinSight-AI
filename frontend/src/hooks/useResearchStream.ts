import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { API_URL, getSession, refreshSession } from "../api/client";
import { endpoints } from "../api/endpoints";
import type { ResearchEvent } from "../types";
import { active } from "../utils";

export interface Frame {
  id?: string;
  event?: string;
  data: string;
}
export function parseFrame(frame: string): Frame | null {
  const result: Frame = { data: "" };
  const data: string[] = [];
  for (const line of frame.split(/\r?\n|\r/)) {
    if (!line || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    const value = colon === -1 ? "" : line.slice(colon + 1).replace(/^ /, "");
    if (field === "data") data.push(value);
    if (field === "id" && !value.includes("\0")) result.id = value;
    if (field === "event") result.event = value;
  }
  if (!data.length) return null;
  result.data = data.join("\n");
  return result;
}
export class SSEDecoder {
  private buffer = "";
  push(text: string): Frame[] {
    this.buffer += text;
    const frames: Frame[] = [];
    for (;;) {
      const match = /\r\n\r\n|\n\n|\r\r|\r\n\n|\n\r\n/.exec(this.buffer);
      if (!match) break;
      const frame = parseFrame(this.buffer.slice(0, match.index));
      this.buffer = this.buffer.slice(match.index + match[0].length);
      if (frame) frames.push(frame);
    }
    return frames;
  }
}
export function nextCursor(last: number, frame: Frame) {
  if (
    frame.event === "heartbeat" ||
    frame.id === undefined ||
    !/^\d+$/.test(frame.id)
  )
    return last;
  const sequence = Number(frame.id);
  return Number.isSafeInteger(sequence) && sequence > last ? sequence : last;
}
export function useResearchStream(
  id: string | undefined,
  enabled: boolean,
  owner: string | undefined,
) {
  type Connection =
    "idle" | "connecting" | "live" | "reconnecting" | "polling" | "closed";
  const scope = owner && id ? owner + ":" + id : "";
  const [stream, setStream] = useState<{
    scope: string;
    events: ResearchEvent[];
    connection: Connection;
  }>({
    scope: "",
    events: [],
    connection: "idle",
  });
  const client = useQueryClient();
  useEffect(() => {
    if (!id || !enabled || !owner) return;
    const controller = new AbortController();
    let cursor = -1;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const valid = () =>
      !controller.signal.aborted && getSession()?.user.id === owner;
    const setConnection = (connection: Connection) => {
      if (valid())
        setStream((previous) => ({
          scope,
          connection,
          events: previous.scope === scope ? previous.events : [],
        }));
    };
    const finish = () => {
      if (!valid()) return;
      setConnection("closed");
      void client.invalidateQueries({ queryKey: ["job", id] });
      void client.invalidateQueries({ queryKey: ["report", id] });
      void client.invalidateQueries({ queryKey: ["history"] });
      void client.invalidateQueries({ queryKey: ["conversation"] });
    };
    async function start() {
      for (let attempt = 0; attempt < 4 && valid(); attempt++) {
        setConnection(attempt ? "reconnecting" : "connecting");
        try {
          const token = getSession()?.access_token;
          if (!token) break;
          const response = await fetch(
            API_URL + "/api/research/" + id + "/stream",
            {
              headers: {
                Authorization: "Bearer " + token,
                "Last-Event-ID": String(cursor),
              },
              signal: controller.signal,
            },
          );
          if (response.status === 401) {
            if (getSession()?.access_token === token) await refreshSession();
            continue;
          }
          if (!response.ok || !response.body)
            throw new Error("Stream unavailable");
          setConnection("live");
          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          const parser = new SSEDecoder();
          try {
            while (valid()) {
              const { value, done } = await reader.read();
              if (done) break;
              for (const frame of parser.push(
                decoder.decode(value, { stream: true }),
              )) {
                const sequence = nextCursor(cursor, frame);
                if (sequence === cursor) continue;
                try {
                  const data = JSON.parse(frame.data) as ResearchEvent;
                  if (data.sequence !== sequence || data.research_id !== id)
                    continue;
                  cursor = sequence;
                  if (!valid()) return;
                  setStream((previous) => ({
                    scope,
                    connection: "live",
                    events: [
                      ...(previous.scope === scope
                        ? previous.events.filter(
                            (event) => event.sequence < data.sequence,
                          )
                        : []),
                      data,
                    ],
                  }));
                  if (data.final_status && !active(data.final_status)) finish();
                } catch {
                  /* Ignore malformed events without advancing cursor. */
                }
              }
            }
          } finally {
            await reader.cancel().catch(() => null);
            reader.releaseLock();
          }
          if (!valid()) return;
          const job = await endpoints.job(id!);
          if (!active(job.status)) {
            finish();
            return;
          }
        } catch {
          if (!valid()) return;
        }
        if (attempt < 3)
          await new Promise<void>((resolve) => {
            const done = () => {
              clearTimeout(timer);
              controller.signal.removeEventListener("abort", done);
              resolve();
            };
            timer = setTimeout(done, Math.min(1000 * 2 ** attempt, 4000));
            controller.signal.addEventListener("abort", done, { once: true });
          });
      }
      if (valid()) setConnection("polling");
    }
    void start();
    return () => {
      controller.abort();
      if (timer) clearTimeout(timer);
    };
  }, [id, enabled, owner, client, scope]);
  return stream.scope === scope
    ? { events: stream.events, connection: stream.connection }
    : { events: [], connection: "idle" as const };
}
