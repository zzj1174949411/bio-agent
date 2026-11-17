import { ApiError, type ApiClient } from "../../api/client";
import type { GeoSearchState } from "../../api/types";

// Events are notifications, not authority to replace a chat's linked search.
export function createGeoSearchSync(
  api: Pick<ApiClient, "conversations" | "geoSearch">,
  projectId: string,
  conversationId: string,
  apply: (search: GeoSearchState | null) => void,
  fail: (error: unknown) => void,
) {
  let generation = 0;
  let scheduled = false;
  let disposed = false;
  const current = async () => {
    const page = await api.conversations(projectId);
    const chat = page.items.find(item => item.id === conversationId);
    if (!chat) throw new ApiError("CONVERSATION_NOT_FOUND", 404);
    return chat.geo_search_id ?? null;
  };
  const refresh = () => {
    if (disposed) return;
    generation++;
    if (scheduled) return;
    scheduled = true;
    queueMicrotask(() => {
      scheduled = false;
      const version = generation;
      const valid = () => !disposed && version === generation;
      void (async () => {
        try {
          const id = await current();
          if (!valid()) return;
          let search: GeoSearchState | null = null;
          try {
            if (id) search = await api.geoSearch(id, conversationId);
          } catch (error) {
            if (!valid()) return;
            // A retry may have replaced the pointer while this GET was pending.
            // Recheck once; a missing *current* search remains a visible error.
            if (error instanceof ApiError && error.status === 404) {
              const replacement = await current();
              if (!valid()) return;
              if (replacement !== id) { refresh(); return; }
            }
            throw error;
          }
          if (valid()) apply(search);
        } catch (error) {
          if (valid()) fail(error);
        }
      })();
    });
  };
  return { refresh, dispose: () => { disposed = true; generation++; } };
}
