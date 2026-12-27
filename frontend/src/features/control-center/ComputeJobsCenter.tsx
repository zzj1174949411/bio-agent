import { useCallback, useEffect, useState, type FormEvent } from 'react';
import type { AuditEvent, AuthUser, UserRole } from '../../api/auth';
import type { ApiClient } from '../../api/client';
import type { ComputeJob, ComputeJobType } from '../../api/compute';
import './compute-jobs.css';

interface ComputeJobsCenterProps {
  api: ApiClient;
  deployMode: 'local' | 'server';
  currentUser: AuthUser | null;
}

const JOB_LABELS: Record<ComputeJobType, string> = {
  aidd_molecule_audit: 'AIDD 分子筛选与 ADMET 审计 (RDKit)',
  aidd_split_eval: 'AIDD 划分评测与偏移归因',
  aidd_md_audit: 'MD 稳定性与 MM-GBSA 物理审计',
  aidd_pocket_parse: '3D 蛋白-配体结合口袋解析 (1IEP / PDB)',
};

export function ComputeJobsCenter({ api, deployMode, currentUser }: ComputeJobsCenterProps) {
  const [jobs, setJobs] = useState<ComputeJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [jobType, setJobType] = useState<ComputeJobType>('aidd_molecule_audit');
  const [useDemo, setUseDemo] = useState(true);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [shareTargets, setShareTargets] = useState<Record<string, string>>({});

  // Admin state
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [newUsername, setNewUsername] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [newRole, setNewRole] = useState<UserRole>('researcher');

  const isViewer = currentUser?.role === 'viewer';
  const isAdmin = currentUser?.role === 'admin';

  const loadJobs = useCallback(async () => {
    if (deployMode !== 'server' || !currentUser) {
      setLoading(false);
      return;
    }
    try {
      const res = await api.listComputeJobs();
      setJobs(res.jobs);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载计算队列失败');
    } finally {
      setLoading(false);
    }
  }, [api, deployMode, currentUser]);

  const loadAdminData = useCallback(async () => {
    if (!isAdmin) return;
    try {
      const [uRes, aRes] = await Promise.all([api.listAuthUsers(), api.listAuditLogs(25)]);
      setUsers(uRes.users);
      setAuditEvents(aRes.events);
    } catch {
      // Ignore partial admin fetch errors
    }
  }, [api, isAdmin]);

  useEffect(() => {
    void loadJobs();
    void loadAdminData();
  }, [loadJobs, loadAdminData]);

  // Auto-poll every 3s while any job is QUEUED or RUNNING
  useEffect(() => {
    const hasActive = jobs.some((j) => j.status === 'QUEUED' || j.status === 'RUNNING');
    if (!hasActive) return;
    const timer = setInterval(() => {
      void loadJobs();
    }, 3000);
    return () => clearInterval(timer);
  }, [jobs, loadJobs]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const form = new FormData();
      form.append('job_type', jobType);
      form.append('use_demo', String(useDemo));
      if (!useDemo && uploadFile) {
        const field =
          jobType === 'aidd_molecule_audit'
            ? 'candidates_file'
            : jobType === 'aidd_split_eval'
              ? 'oof_file'
              : jobType === 'aidd_md_audit'
                ? 'md_file'
                : 'pdb_file';
        form.append(field, uploadFile);
      }
      const created = await api.submitComputeJob(form);
      setNotice(`任务 ${created.job_id.slice(0, 8)} 已入队 Redis，等待独立 Worker 消费。`);
      setUploadFile(null);
      await loadJobs();
      await loadAdminData();
    } catch (err) {
      setError(err instanceof Error ? err.message : '提交任务失败');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async (jobId: string) => {
    setError(null);
    try {
      await api.cancelComputeJob(jobId);
      setNotice(`任务 ${jobId.slice(0, 8)} 已请求取消。`);
      await loadJobs();
    } catch (err) {
      setError(err instanceof Error ? err.message : '取消失败');
    }
  };

  const handleShare = async (jobId: string) => {
    const target = (shareTargets[jobId] ?? '').trim();
    if (!target) return;
    setError(null);
    try {
      await api.shareComputeJob(jobId, target);
      setNotice(`已授权只读用户 ${target} 查看任务 ${jobId.slice(0, 8)}。`);
      setShareTargets((prev) => ({ ...prev, [jobId]: '' }));
      await loadAdminData();
    } catch (err) {
      setError(err instanceof Error ? err.message : '分享授权失败');
    }
  };

  const handleRecover = async () => {
    setError(null);
    try {
      const res = await api.recoverComputeJobs(300);
      setNotice(`僵死任务恢复完成：处理 ${res.recovered_job_ids.length} 条记录。`);
      await loadJobs();
      await loadAdminData();
    } catch (err) {
      setError(err instanceof Error ? err.message : '恢复操作失败');
    }
  };

  const handleCreateUser = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      const res = await api.createAuthUser({
        username: newUsername.trim(),
        password: newPassword,
        role: newRole,
      });
      setNotice(`已创建用户 ${res.user.username}（${res.user.role}）。`);
      setNewUsername('');
      setNewPassword('');
      await loadAdminData();
    } catch (err) {
      setError(err instanceof Error ? err.message : '创建用户失败');
    }
  };

  if (deployMode !== 'server') {
    return (
      <section className="compute-center" aria-label="异步计算队列">
        <div className="compute-card">
          <p className="compute-eyebrow">SERVER-MODE ASYNC COMPUTE QUEUE</p>
          <h2>当前为本地单机模式（local）</h2>
          <p className="compute-muted">
            本地模式下所有计算直接在工作台执行，无需登录与 Redis。部署到阿里云服务器并启用
            <code>docker-compose.server.yml</code>（<code>BIOAGENT_DEPLOY_MODE=server</code>）后，本页将自动启用
            Redis 异步队列、独立 Worker 进程监控、RBAC 用户隔离与 SHA-256 产物下载。
          </p>
        </div>
      </section>
    );
  }

  return (
    <section className="compute-center" aria-label="异步计算队列">
      <div className="compute-header">
        <div>
          <p className="compute-eyebrow">REDIS QUEUE · SEPARATE WORKER · SHA-256 PROVENANCE</p>
          <h2>异步计算任务队列控制台</h2>
        </div>
        <div className="compute-header-actions">
          <button type="button" className="compute-btn-secondary" onClick={() => void loadJobs()}>
            刷新队列
          </button>
          {isAdmin ? (
            <button type="button" className="compute-btn-secondary" onClick={() => void handleRecover()}>
              恢复僵死任务
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="compute-alert is-error" role="alert">
          错误：{error}
        </div>
      ) : null}
      {notice ? <div className="compute-alert is-ok">{notice}</div> : null}

      {isViewer ? (
        <div className="compute-card">
          <strong>当前角色为 Viewer（只读权限）</strong>
          <p className="compute-muted">
            你可以查看并下载被显式分享给你的任务及带 SHA-256 校验的产物，不可提交或取消计算任务。
          </p>
        </div>
      ) : (
        <form className="compute-card compute-submit-form" onSubmit={handleSubmit}>
          <h3>提交新异步任务至 Redis 队列</h3>
          <div className="compute-form-row">
            <label>
              <span>计算工具类型</span>
              <select
                value={jobType}
                onChange={(e) => setJobType(e.target.value as ComputeJobType)}
              >
                {(Object.keys(JOB_LABELS) as ComputeJobType[]).map((key) => (
                  <option key={key} value={key}>
                    {JOB_LABELS[key]}
                  </option>
                ))}
              </select>
            </label>

            <label className="compute-checkbox">
              <input
                type="checkbox"
                checked={useDemo}
                onChange={(e) => setUseDemo(e.target.checked)}
              />
              <span>使用内置 ABL1 示例数据</span>
            </label>

            {!useDemo ? (
              <label>
                <span>上传输入文件（CSV / PDB）</span>
                <input
                  type="file"
                  accept=".csv,.pdb"
                  onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                />
              </label>
            ) : null}

            <button type="submit" className="compute-btn-primary" disabled={submitting}>
              {submitting ? '入队中...' : '提交至 Redis 队列'}
            </button>
          </div>
        </form>
      )}

      <div className="compute-card">
        <h3>任务列表（共 {jobs.length} 条）</h3>
        {loading ? (
          <p className="compute-muted">正在加载任务队列...</p>
        ) : jobs.length === 0 ? (
          <p className="compute-muted">暂无可见计算任务。</p>
        ) : (
          <div className="compute-table-wrap">
            <table className="compute-table">
              <thead>
                <tr>
                  <th>任务 ID</th>
                  <th>工具类型</th>
                  <th>状态</th>
                  <th>执行 Worker</th>
                  <th>所属用户</th>
                  <th>SHA-256 产物下载</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((job) => (
                  <tr key={job.job_id}>
                    <td>
                      <code>{job.job_id.slice(0, 8)}</code>
                    </td>
                    <td>{JOB_LABELS[job.job_type as ComputeJobType] ?? job.job_type}</td>
                    <td>
                      <span className={`compute-badge is-${job.status.toLowerCase()}`}>
                        {job.status}
                      </span>
                    </td>
                    <td>
                      <code>{job.worker_id ?? '等待分配'}</code>
                    </td>
                    <td>{job.owner_username}</td>
                    <td>
                      {job.artifacts.length === 0 ? (
                        <span className="compute-muted">—</span>
                      ) : (
                        <div className="compute-artifacts">
                          {job.artifacts.map((name) => (
                            <a
                              key={name}
                              href={api.computeArtifactUrl(job.job_id, name)}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {name}
                            </a>
                          ))}
                        </div>
                      )}
                    </td>
                    <td>
                      {!isViewer ? (
                        <div className="compute-row-actions">
                          {job.status === 'QUEUED' || job.status === 'RUNNING' ? (
                            <button
                              type="button"
                              className="compute-btn-small"
                              onClick={() => void handleCancel(job.job_id)}
                            >
                              取消
                            </button>
                          ) : null}
                          <input
                            type="text"
                            className="compute-share-input"
                            placeholder="分享给用户名"
                            value={shareTargets[job.job_id] ?? ''}
                            onChange={(e) =>
                              setShareTargets((prev) => ({ ...prev, [job.job_id]: e.target.value }))
                            }
                          />
                          <button
                            type="button"
                            className="compute-btn-small"
                            onClick={() => void handleShare(job.job_id)}
                          >
                            授权只读
                          </button>
                        </div>
                      ) : (
                        <span className="compute-muted">只读</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {isAdmin ? (
        <div className="compute-admin-grid">
          <form className="compute-card" onSubmit={handleCreateUser}>
            <h3>管理员 · 创建用户（RBAC）</h3>
            <div className="compute-admin-form">
              <input
                type="text"
                required
                placeholder="用户名（3-64 字符）"
                value={newUsername}
                onChange={(e) => setNewUsername(e.target.value)}
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="初始密码（至少 8 位）"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
              <select value={newRole} onChange={(e) => setNewRole(e.target.value as UserRole)}>
                <option value="researcher">Researcher</option>
                <option value="viewer">Viewer</option>
                <option value="admin">Admin</option>
              </select>
              <button type="submit" className="compute-btn-primary">
                创建账号
              </button>
            </div>
            <div className="compute-user-list">
              {users.map((u) => (
                <span key={u.user_id} className="compute-user-chip">
                  {u.username} · {u.role}
                </span>
              ))}
            </div>
          </form>

          <div className="compute-card">
            <h3>管理员 · 最近安全审计日志</h3>
            <ul className="compute-audit-list">
              {auditEvents.slice(0, 10).map((ev) => (
                <li key={ev.event_id}>
                  <code>{ev.action}</code> · {ev.actor_username ?? 'system'} ({ev.status}) ·{' '}
                  <span>{ev.resource_type}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}
    </section>
  );
}
