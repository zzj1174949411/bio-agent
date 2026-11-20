import { useEffect, useRef, useState } from "react";
import type { ApiClient } from "../../api/client";
import type { ResearchWorkflow } from "../../api/types";

export function useWorkflow(api: ApiClient, chat: string, ready: boolean) {
  const [run, setRun] = useState<ResearchWorkflow | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const session = useRef<AbortController | null>(null);
  const mutation = useRef(0);
  const decideInFlight = useRef(false);

  function apply(value: ResearchWorkflow) {
    if (value.conversation_id !== chat) return;
    setRun(current => current?.id === value.id && (
      current.revision > value.revision ||
      (current.revision === value.revision && current.state_version >= value.state_version)
    ) ? current : value);
  }

  useEffect(() => {
    setRun(null); setError(""); setBusy(false); decideInFlight.current = false;
    if (!ready) return;
    const lifetime = new AbortController();
    session.current = lifetime;
    let loading = false;
    async function read() {
      if (loading || decideInFlight.current) return;
      loading = true;
      const version = mutation.current;
      try {
        const fresh = await api.latestWorkflow(chat, lifetime.signal);
        if (!lifetime.signal.aborted && version === mutation.current && fresh?.plan) apply(fresh);
      } catch {
        // A periodic read never replaces an already rendered state.
      } finally { loading = false; }
    }
    void read();
    const timer = setInterval(() => void read(), 1200);
    return () => { lifetime.abort(); clearInterval(timer); };
  }, [api, chat, ready]);

  async function decide(action: "approve" | "cancel") {
    const active = session.current;
    if (!run || !active || active.signal.aborted || decideInFlight.current) return;
    decideInFlight.current = true;
    ++mutation.current;
    setBusy(true); setError("");
    try {
      const updated = await api.decideWorkflow(run, action);
      if (!active.signal.aborted) apply(updated);
    } catch {
      if (!active.signal.aborted) setError("工作流状态可能已变化，请核对当前方案后重试。");
    } finally {
      if (!active.signal.aborted) {
        decideInFlight.current = false;
        setBusy(false);
      }
    }
  }
  return { run, error, busy, decide };
}
