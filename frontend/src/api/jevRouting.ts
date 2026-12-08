import { appApiBase } from "../apps/links";

export const jevModels = ["jev-1.14.0", "jev-1.13.0"] as const;
export type JevModel = (typeof jevModels)[number];

export type JevSettings = {
  provider: "typesafe";
  enabled: boolean;
  model: JevModel;
  revision: number;
  credential_configured: boolean;
  credential_cleanup_pending: boolean;
  status: "disabled" | "missing_credential" | "secret_store_unavailable" | "configured";
};

export class JevSettingsFailure extends Error {
  constructor(public readonly status: number) {
    super("Jev settings request failed");
  }
}

async function read<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...init, cache: "no-store" });
  if (!response.ok) throw new JevSettingsFailure(response.status);
  return response.json() as Promise<T>;
}

export function createJevRoutingApi(apiBase = appApiBase) {
  const base = `${apiBase}/workbench`;
  const endpoint = `${base}/jev-routing`;

  async function write(path: string, method: string, body?: object): Promise<JevSettings> {
    const { csrf_token } = await read<{ csrf_token: string }>(`${base}/bootstrap`);
    return read(path, {
      method,
      headers: { "X-CSRF-Token": csrf_token, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  }

  return {
    get: (signal?: AbortSignal) => read<JevSettings>(endpoint, { signal }),
    save: (settings: Pick<JevSettings, "enabled" | "model">, expected_revision: number) =>
      write(endpoint, "PATCH", { ...settings, expected_revision }),
    saveCredential: (key: string, expected_revision: number) =>
      write(`${endpoint}/credential`, "PUT", { key, expected_revision }),
    clearCredential: (revision: number) =>
      write(`${endpoint}/credential?expected_revision=${revision}`, "DELETE"),
  };
}

export const jevRoutingApi = createJevRoutingApi();
