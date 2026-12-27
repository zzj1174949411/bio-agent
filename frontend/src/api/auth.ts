export type UserRole = 'admin' | 'researcher' | 'viewer';

export interface AuthUser {
  user_id: string;
  username: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthStatus {
  deploy_mode: 'local' | 'server';
  authenticated: boolean;
  user: AuthUser | null;
  csrf_token: string | null;
}

export interface AuthSession {
  user: AuthUser;
  csrf_token: string;
  expires_at: string;
}

export interface AuditEvent {
  event_id: string;
  actor_user_id: string | null;
  actor_username: string | null;
  actor_role: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  detail: Record<string, unknown>;
  created_at: string;
}
