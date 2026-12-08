import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../../api/client";
import { createGeoSearchSync } from "./geoSearchSync";

const state = (id: string) => ({ id, source_id: null });
const flush = async () => { for (let n = 0; n < 12; n++) await Promise.resolve(); };
function fixture(pointer: string | null = "B") {
  const api = {
    conversations: vi.fn().mockResolvedValue({ items: [{ id: "chat", geo_search_id: pointer }] }),
    geoSearch: vi.fn(async (id: string) => state(id)),
  };
  const apply = vi.fn(); const fail = vi.fn();
  const sync = createGeoSearchSync(api as never, "project", "chat", apply, fail);
  return { api, apply, fail, sync };
}

describe("authoritative GEO search refresh", () => {
  it("coalesces historical notifications and reads only the current linked search", async () => {
    const f = fixture();
    f.sync.refresh(); f.sync.refresh(); f.sync.refresh();
    await flush();
    expect(f.api.conversations).toHaveBeenCalledTimes(1);
    expect(f.api.geoSearch).toHaveBeenCalledExactlyOnceWith("B", "chat");
    expect(f.apply).toHaveBeenLastCalledWith(state("B"));
    expect(f.fail).not.toHaveBeenCalled();
  });
  it.each(["success", "failure"])("discards late old-search %s after a retry", async (outcome) => {
    const f = fixture("A"); let finish!: (value: never) => void; let reject!: (error: Error) => void;
    f.api.geoSearch.mockImplementationOnce(() => new Promise((resolve, fail) => { finish = resolve; reject = fail; }));
    f.sync.refresh(); await flush();
    f.api.conversations.mockResolvedValue({ items: [{ id: "chat", geo_search_id: "B" }] });
    f.sync.refresh(); await flush();
    if (outcome === "success") finish(state("A") as never); else reject(new ApiError("GEO_SEARCH_NOT_FOUND", 404));
    await flush();
    expect(f.apply).toHaveBeenCalledExactlyOnceWith(state("B"));
    expect(f.fail).not.toHaveBeenCalled();
  });
  it("rechecks a 404 and follows a replaced pointer without hiding current failures", async () => {
    const f = fixture("A");
    f.api.geoSearch.mockRejectedValueOnce(new ApiError("GEO_SEARCH_NOT_FOUND", 404));
    f.api.conversations.mockResolvedValueOnce({ items: [{ id: "chat", geo_search_id: "A" }] });
    f.api.conversations.mockResolvedValue({ items: [{ id: "chat", geo_search_id: "B" }] });
    f.sync.refresh(); await flush();
    expect(f.apply).toHaveBeenLastCalledWith(state("B"));
    expect(f.fail).not.toHaveBeenCalled();
  });
  it("surfaces a real 404 for the unchanged current pointer", async () => {
    const f = fixture(); const error = new ApiError("GEO_SEARCH_NOT_FOUND", 404);
    f.api.geoSearch.mockRejectedValue(error);
    f.sync.refresh(); await flush();
    expect(f.fail).toHaveBeenCalledExactlyOnceWith(error);
    expect(f.apply).not.toHaveBeenCalled();
  });
  it("does not apply results after the chat is unmounted", async () => {
    const f = fixture(); let finish!: (value: never) => void;
    f.api.geoSearch.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
    f.sync.refresh(); await flush(); f.sync.dispose(); finish(state("B") as never); await flush();
    expect(f.apply).not.toHaveBeenCalled(); expect(f.fail).not.toHaveBeenCalled();
  });
});
