export const MODEL_DIRECTORY_EVENT = 'bioagent.models.changed';
export function announceModelsChanged() {
  window.dispatchEvent(new Event(MODEL_DIRECTORY_EVENT));
  // Only a change nonce crosses tabs. Model configuration and credentials stay on the server.
  try { localStorage.setItem(MODEL_DIRECTORY_EVENT, `${Date.now()}:${Math.random()}`); } catch { /* Focus/polling still refresh the directory. */ }
}
