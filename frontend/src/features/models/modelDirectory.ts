import { useCallback, useEffect, useRef, useState } from 'react';
import type { ApiClient } from '../../api/client';
import type { ModelProfile } from '../../api/types';
import { MODEL_DIRECTORY_EVENT } from '../../api/modelDirectoryEvents';

export function useModelDirectory(api: ApiClient, enabled = true) {
  const [profiles, setProfiles] = useState<ModelProfile[]>([]);
  const [busy, setBusy] = useState(true), [error, setError] = useState(false);
  const refreshRef = useRef<() => Promise<boolean>>(async () => false);
  const loaded = useRef(false), previousApi = useRef(api);
  useEffect(() => {
    if (previousApi.current !== api) { previousApi.current = api; loaded.current = false; setProfiles([]); }
    // Pausing protects an open editor, but its very first directory must still load.
    if (!enabled && loaded.current) { setBusy(false); return; }
    let alive = true, again = false, flight: Promise<boolean> | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = (): Promise<boolean> => {
      if (!alive) return Promise.resolve(false);
      if (flight) { again = true; return flight; }
      clearTimeout(timer); setBusy(true);
      flight = (async () => {
        let ok = false;
        do {
          again = false;
          try {
            const value = await api.profiles();
            if (!alive) return false;
            loaded.current = true;
            setProfiles(current => value.items.map(item => current.find(old => old.id === item.id && JSON.stringify(old) === JSON.stringify(item)) ?? item));
            setError(false); ok = true;
          } catch { if (alive) setError(true); ok = false; }
        } while (again && alive);
        return ok;
      })().finally(() => {
        flight = null;
        if (alive) { setBusy(false); if (enabled) timer = setTimeout(tick, 30000); }
      });
      return flight;
    };
    const tick = () => { if (!alive) return; if (document.visibilityState === 'visible') void load(); else timer = setTimeout(tick, 30000); };
    refreshRef.current = load;
    const refresh = () => { if (document.visibilityState === 'visible') void load(); };
    const changed = () => { void load(); };
    const storage = (event: StorageEvent) => { if (event.key === MODEL_DIRECTORY_EVENT) changed(); };
    if (enabled) { window.addEventListener(MODEL_DIRECTORY_EVENT, changed); window.addEventListener('focus', refresh);
      window.addEventListener('storage', storage); document.addEventListener('visibilitychange', refresh); }
    void load();
    return () => { alive = false; clearTimeout(timer); window.removeEventListener(MODEL_DIRECTORY_EVENT, changed); window.removeEventListener('focus', refresh); window.removeEventListener('storage', storage); document.removeEventListener('visibilitychange', refresh); refreshRef.current = async () => false; };
  }, [api, enabled]);
  const refresh = useCallback(() => refreshRef.current(), []);
  return { profiles, setProfiles, busy, error, refresh };
}
