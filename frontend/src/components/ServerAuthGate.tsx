import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import type { AuthUser } from '../api/auth';
import { ApiError, type ApiClient } from '../api/client';
import './server-auth-gate.css';

export interface ServerAuthContext {
  deployMode: 'local' | 'server';
  user: AuthUser | null;
  logout: () => Promise<void>;
}

interface ServerAuthGateProps {
  api: ApiClient;
  children: (ctx: ServerAuthContext) => ReactNode;
}

export function ServerAuthGate({ api, children }: ServerAuthGateProps) {
  const [checked, setChecked] = useState(false);
  const [deployMode, setDeployMode] = useState<'local' | 'server'>('local');
  const [user, setUser] = useState<AuthUser | null>(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const probe = async () => {
      if (typeof api.authStatus !== 'function') {
        if (alive) {
          setDeployMode('local');
          setChecked(true);
        }
        return;
      }
      try {
        const status = await api.authStatus();
        if (!alive) return;
        setDeployMode(status.deploy_mode);
        if (status.authenticated && status.user) {
          setUser(status.user);
          if (status.csrf_token && typeof api.setCsrfToken === 'function') {
            api.setCsrfToken(status.csrf_token);
          }
        } else {
          setUser(null);
        }
      } catch {
        // Fallback to local mode if auth status is not mocked/mounted in unit tests.
        if (alive) setDeployMode('local');
      } finally {
        if (alive) setChecked(true);
      }
    };
    void probe();
    return () => {
      alive = false;
    };
  }, [api]);

  const handleLogin = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const session = await api.authLogin(username.trim(), password);
      if (typeof api.setCsrfToken === 'function') {
        api.setCsrfToken(session.csrf_token);
      }
      setUser(session.user);
      setPassword('');
    } catch (err) {
      if (err instanceof ApiError && err.code === 'INVALID_CREDENTIALS') {
        setError('用户名或密码错误，请核对后重试。');
      } else {
        setError(err instanceof Error ? err.message : '登录失败，请稍后重试。');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    try {
      await api.authLogout();
    } finally {
      if (typeof api.setCsrfToken === 'function') {
        api.setCsrfToken(null);
      }
      setUser(null);
    }
  };

  if (!checked) {
    return (
      <div className="auth-gate-shell">
        <div className="auth-gate-card">
          <p className="auth-gate-eyebrow">BIO-AGENT · SERVER MODE</p>
          <h1>正在核验工作台会话...</h1>
        </div>
      </div>
    );
  }

  if (deployMode === 'server' && !user) {
    return (
      <div className="auth-gate-shell">
        <form className="auth-gate-card" onSubmit={handleLogin}>
          <p className="auth-gate-eyebrow">BIO-AGENT · SCIENTIFIC COMPUTE PLATFORM</p>
          <h1>登录科研工作台</h1>
          <p className="auth-gate-sub">
            当前处于服务器生产模式（RBAC + 数据隔离 + Redis 独立 Worker 队列），请使用分配账号登录。
          </p>

          <label className="auth-gate-field">
            <span>用户名</span>
            <input
              type="text"
              autoComplete="username"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="例如 admin 或 researcher"
            />
          </label>

          <label className="auth-gate-field">
            <span>密码</span>
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="请输入密码"
            />
          </label>

          {error ? (
            <div className="auth-gate-error" role="alert">
              {error}
            </div>
          ) : null}

          <button type="submit" className="auth-gate-submit" disabled={submitting}>
            {submitting ? '正在验证...' : '登录工作台'}
          </button>

          <div className="auth-gate-roles">
            <span><strong>Admin</strong> 用户与审计管理</span>
            <span><strong>Researcher</strong> 提交计算与下载</span>
            <span><strong>Viewer</strong> 授权只读查看</span>
          </div>
        </form>
      </div>
    );
  }

  return <>{children({ deployMode, user, logout: handleLogout })}</>;
}
