import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { StreamMessage } from "./types";

type Status = "connecting" | "live" | "offline";
interface StreamState {
  status: Status;
  simNow: string | null;
  feed: StreamMessage[];
  subscribe: (fn: (m: StreamMessage) => void) => () => void;
}

const StreamContext = createContext<StreamState | null>(null);
const FEED_TYPES = new Set(["exception.opened", "disruption.started", "disruption.ended", "shipment.mitigated", "shipment.event", "model.trained"]);

/**
 * Opens one Server-Sent Events connection per session. The JWT never goes in the
 * URL: a one-time ticket is fetched first. Ticks invalidate cached queries so
 * dashboards refresh from the API rather than from pushed numbers.
 */
export function StreamProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<Status>("connecting");
  const [simNow, setSimNow] = useState<string | null>(null);
  const [feed, setFeed] = useState<StreamMessage[]>([]);
  const listeners = useRef(new Set<(m: StreamMessage) => void>());

  useEffect(() => {
    let es: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let closed = false;
    let attempt = 0;
    let lastInvalidate = 0;

    const connect = async () => {
      setStatus("connecting");
      try {
        const { ticket } = await api<{ ticket: string }>("/auth/stream-ticket", { method: "POST" });
        if (closed) return;
        es = new EventSource(`/api/stream?ticket=${encodeURIComponent(ticket)}`);
        es.onopen = () => {
          attempt = 0;
          setStatus("live");
        };
        es.onmessage = (ev) => {
          let msg: StreamMessage;
          try {
            msg = JSON.parse(ev.data);
          } catch {
            return;
          }
          if (msg.type === "tick") {
            setSimNow(String(msg.data.sim_now));
            const now = Date.now();
            if (now - lastInvalidate > 4000) {
              lastInvalidate = now;
              qc.invalidateQueries({ predicate: (q) => q.meta?.live === true });
            }
          }
          if (msg.type.startsWith("exception.")) qc.invalidateQueries({ queryKey: ["exceptions"] });
          if (msg.type.startsWith("disruption.")) qc.invalidateQueries({ queryKey: ["disruptions"] });
          if (msg.type === "exception.opened") qc.invalidateQueries({ queryKey: ["notifications"] });
          if (msg.type.startsWith("model.")) qc.invalidateQueries({ queryKey: ["models"] });
          if (FEED_TYPES.has(msg.type)) setFeed((f) => [msg, ...f].slice(0, 60));
          listeners.current.forEach((fn) => fn(msg));
        };
        es.onerror = () => {
          es?.close();
          setStatus("offline");
          attempt += 1;
          if (!closed) retry = setTimeout(connect, Math.min(15000, 1000 * 2 ** attempt));
        };
      } catch {
        setStatus("offline");
        attempt += 1;
        if (!closed) retry = setTimeout(connect, Math.min(15000, 1000 * 2 ** attempt));
      }
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      es?.close();
    };
  }, [qc]);

  const value: StreamState = {
    status,
    simNow,
    feed,
    subscribe: (fn) => {
      listeners.current.add(fn);
      return () => listeners.current.delete(fn);
    },
  };
  return <StreamContext.Provider value={value}>{children}</StreamContext.Provider>;
}

export function useStream() {
  const ctx = useContext(StreamContext);
  if (!ctx) throw new Error("useStream outside StreamProvider");
  return ctx;
}
