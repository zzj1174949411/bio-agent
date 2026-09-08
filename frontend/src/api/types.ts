export type Project = { id: string; title: string; archived: boolean };
export type Conversation = Project & { project_id: string; selected_profile_id: string | null };
export type Message = { id: string; role: "user" | "assistant"; content: string; partial: boolean; dataset_ids: string[] };
export type Turn = { id: string; status: string; run_id: string | null; input_revision: number; pending_input: { request_id: string; revision: number; question: string } | null };
export type ModelProfile = { id: string; label: string; provider: string; model: string; base_url: string; credential_configured: boolean; revision?: number; structured_method?: string; thinking?: string };
