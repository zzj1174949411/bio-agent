import { useEffect, useMemo, useRef, useState } from 'react';
import { ApiClient } from '../../api/client';
import { agentConversationHref, sourceNames, taskStage, type TaskStatus } from '../../api/controlCenter';
import { AiddAuditCenter } from '../../features/control-center/AiddAuditCenter';
import { ComputeJobsCenter } from '../../features/control-center/ComputeJobsCenter';
import { TaskMonitor } from '../../features/control-center/ControlCenter';
import { EvaluationCenter } from '../../features/control-center/EvaluationCenter';
import { KnowledgeOperations } from '../../features/control-center/KnowledgeOperations';
import { ModelCenter } from '../../features/control-center/ModelCenter';
import { UsageCenter } from '../../features/control-center/UsageCenter';
import { ServerAuthGate, type ServerAuthContext } from '../../components/ServerAuthGate';
import { appApiBase, appLinks } from '../links';
import './dashboard.css';

type ConsoleTab = 'overview' | 'aidd' | 'compute' | 'knowledge' | 'resources' | 'evaluations';
type ResourceSubTab = 'models' | 'usage';

const statusNames: Record<TaskStatus, string> = {
  PREPARING: '准备中',
  WAITING: '等待处理',
  QUEUED: '排队中',
  RUNNING: '运行记录',
  SUCCEEDED: '已完成',
  FAILED: '失败',
  CANCELLED: '已取消',
  UNKNOWN: '待核验',
};

const number = (value: number | null | undefined) => (value == null ? '—' : value.toLocaleString('zh-CN'));

function useFeed<T>(loader: (signal: AbortSignal) => Promise<T>) {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(true);
  const refresh = useRef<() => void>(() => {});
  useEffect(() => {
    let alive = true;
    let loading = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | undefined;
    const load = async () => {
      if (!alive || loading) return;
      loading = true;
      clearTimeout(timer);
      setBusy(true);
      controller = new AbortController();
      try {
        const result = await loader(controller.signal);
        if (alive) {
          setValue(result);
          setError(false);
        }
      } catch {
        if (alive) setError(true);
      } finally {
        loading = false;
        if (alive) {
          setBusy(false);
          timer = setTimeout(() => void load(), 5000);
        }
      }
    };
    refresh.current = () => void load();
    void load();
    return () => {
      alive = false;
      clearTimeout(timer);
      controller?.abort();
    };
  }, [loader]);
  return { value, error, busy, refresh };
}

function Mark({ kind }: { kind: 'agent' | 'knowledge' | 'control' | 'aidd' }) {
  return (
    <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
      <path d="M32 3 58 18v28L32 61 6 46V18Z" stroke="currentColor" opacity=".35" />
      {kind === 'agent' ? (
        <>
          <path d="M22 13c0 16 20 22 20 38M42 13c0 16-20 22-20 38M24 19h16M24 45h16M24 32h16" stroke="currentColor" strokeWidth="2" />
          <circle cx="32" cy="32" r="5" fill="currentColor" opacity=".2" />
        </>
      ) : kind === 'aidd' ? (
        <>
          <path d="M24 22l8-5 8 5v10l-8 5-8-5V22Z" stroke="currentColor" strokeWidth="2.2" />
          <path d="M32 37v10M24 22l-7-4M40 22l7-4" stroke="currentColor" strokeWidth="2" />
          <circle cx="32" cy="47" r="3" fill="currentColor" />
        </>
      ) : kind === 'knowledge' ? (
        <>
          <path d="M18 21c8-7 20-7 28 0v24c-8-7-20-7-28 0Z M32 17v24" stroke="currentColor" strokeWidth="2" />
          <path d="M23 26h4m-4 7h4m10-7h4m-4 7h4" stroke="currentColor" />
        </>
      ) : (
        <>
          <circle cx="32" cy="32" r="11" stroke="currentColor" strokeWidth="2.2" />
          <path d="M32 12v9m0 22v9M12 32h9m22 0h9" stroke="currentColor" strokeWidth="2" />
        </>
      )}
    </svg>
  );
}

function initialViewFromHash(): { tab: ConsoleTab; resource: ResourceSubTab } {
  const hash = window.location.hash;
  if (hash === '#aidd') return { tab: 'aidd', resource: 'models' };
  if (hash === '#compute') return { tab: 'compute', resource: 'models' };
  if (hash === '#knowledge') return { tab: 'knowledge', resource: 'models' };
  if (hash === '#models') return { tab: 'resources', resource: 'models' };
  if (hash === '#usage') return { tab: 'resources', resource: 'usage' };
  if (hash === '#evaluations') return { tab: 'evaluations', resource: 'models' };
  return { tab: 'overview', resource: 'models' };
}

export function Dashboard({ api: supplied }: { api?: ApiClient }) {
  const api = useMemo(() => supplied ?? new ApiClient(appApiBase), [supplied]);
  return (
    <ServerAuthGate api={api}>
      {(auth) => <DashboardShell api={api} auth={auth} />}
    </ServerAuthGate>
  );
}

function DashboardShell({ api, auth }: { api: ApiClient; auth: ServerAuthContext }) {
  const taskLoader = useMemo(() => () => api.controlSnapshot(), [api]);
  const knowledgeLoader = useMemo(
    () => (signal: AbortSignal) => api.controlKnowledge(new URLSearchParams({ limit: '5' }), signal),
    [api],
  );
  const tasks = useFeed(taskLoader);
  const knowledge = useFeed(knowledgeLoader);
  const initial = useMemo(() => initialViewFromHash(), []);
  const [view, setView] = useState<ConsoleTab>(initial.tab);
  const [resourceTab, setResourceTab] = useState<ResourceSubTab>(initial.resource);
  const [showFullTasks, setShowFullTasks] = useState(false);

  useEffect(() => {
    const sync = () => {
      const next = initialViewFromHash();
      setView(next.tab);
      setResourceTab(next.resource);
    };
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);

  useEffect(() => {
    document.title = 'Bio-Agent 科研工作台 · 管理中台';
  }, []);

  const bioAvailable =
    tasks.value && !tasks.value.sources.some((s) => s.id !== 'rag' && s.availability === 'UNAVAILABLE');
  const running = bioAvailable
    ? tasks.value!.tasks.filter((t) => t.source_id !== 'rag' && t.status === 'RUNNING').length
    : null;
  const waiting = bioAvailable
    ? tasks.value!.tasks.filter((t) => t.source_id !== 'rag' && t.status === 'WAITING').length
    : null;
  const counts = knowledge.value?.status_counts;
  const partial =
    tasks.error || knowledge.error || tasks.value?.sources.some((s) => s.availability !== 'AVAILABLE');

  const switchTab = (next: ConsoleTab) => {
    setView(next);
    const hash =
      next === 'aidd'
        ? '#aidd'
        : next === 'compute'
          ? '#compute'
          : next === 'resources'
            ? `#${resourceTab}`
            : next === 'evaluations'
              ? '#evaluations'
              : '';
    window.history.replaceState(
      null,
      '',
      hash ? hash : window.location.pathname + window.location.search,
    );
  };

  return (
    <main className="operations-wall" aria-label="科研管理中台">
      <header className="wall-topbar">
        <a className="wall-brand" href={appLinks.control}>
          <span className="wall-brand-icon">
            <Mark kind="control" />
          </span>
          <span>
            BIO-AGENT<small>UNIFIED RESEARCH CONSOLE</small>
          </span>
        </a>
        <nav role="tablist" aria-label="中台视图" className="wall-tabs">
          {(
            [
              ['overview', '总览与任务'],
              ['aidd', 'AIDD 分子审计'],
              ['compute', '异步计算队列'],
              ['knowledge', '知识运营'],
              ['resources', '模型与用量'],
              ['evaluations', '评测中心'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              role="tab"
              aria-selected={view === id}
              onClick={() => switchTab(id)}
            >
              {label}
            </button>
          ))}
        </nav>
        <div className="wall-live">
          <nav className="wall-quick-nav" aria-label="跨应用切换">
            <a href={appLinks.agent}>生信对话</a>
            <a href={appLinks.knowledge}>知识库</a>
          </nav>
          {auth.deployMode === 'server' && auth.user ? (
            <>
              <span className="auth-user-pill">
                {auth.user.username} · {auth.user.role.toUpperCase()}
              </span>
              <button
                type="button"
                className="auth-logout-btn"
                onClick={() => void auth.logout()}
              >
                退出登录
              </button>
            </>
          ) : null}
          <span className={`live-dot${partial ? ' warning' : ''}`} />
          <span>{partial ? '部分待恢复' : tasks.busy || knowledge.busy ? '同步中' : '已连接'}</span>
          <button
            aria-label="刷新大屏"
            disabled={tasks.busy && knowledge.busy}
            onClick={() => {
              tasks.refresh.current();
              knowledge.refresh.current();
            }}
          >
            ↻ 刷新
          </button>
        </div>
      </header>

      {view === 'overview' ? (
        <div className="wall-overview">
          {(tasks.error || knowledge.error) && (
            <div className="wall-alert" role="alert">
              {tasks.error && (
                <span>任务数据暂不可用{tasks.value ? ' · 当前显示历史快照' : ''}</span>
              )}
              {knowledge.error && (
                <span>知识数据暂不可用{knowledge.value ? ' · 当前显示历史快照' : ''}</span>
              )}
            </div>
          )}

          <section className="wall-portals" aria-label="应用入口">
            <a href={appLinks.agent} className="wall-portal agent-portal" aria-label="进入 Bio-Agent">
              <div className="portal-icon">
                <Mark kind="agent" />
              </div>
              <div>
                <h2>Bio-Agent 生信对话</h2>
                <p>五类组学分析、审批门控与报告溯源</p>
              </div>
              <span className="portal-action">进入 →</span>
            </a>
            <button
              type="button"
              className="wall-portal aidd-portal"
              onClick={() => switchTab('aidd')}
            >
              <div className="portal-icon">
                <Mark kind="aidd" />
              </div>
              <div>
                <h2>AIDD 分子审计台</h2>
                <p>SMILES 清洗、Tanimoto 适用域与 PAINS 过滤</p>
              </div>
              <span className="portal-action">打开 →</span>
            </button>
            <a href={appLinks.knowledge} className="wall-portal knowledge-portal" aria-label="进入知识库">
              <div className="portal-icon">
                <Mark kind="knowledge" />
              </div>
              <div>
                <h2>Knowledge Hub 知识库</h2>
                <p>私有文献解析、混合 RAG 与引用核验</p>
              </div>
              <span className="portal-action">进入 →</span>
            </a>
          </section>

          <section className="wall-metrics" aria-label="全局指标">
            {[
              { id: 'analysis-running', label: '运行中任务', value: running, unit: '个', note: 'Bio-Agent 活跃运行' },
              { id: 'analysis-waiting', label: '待人工审批', value: waiting, unit: '个', note: 'HITL 审批门控' },
              {
                id: 'library-total',
                label: '已登记知识库',
                value: knowledge.value?.bases.length,
                unit: '个',
                note: knowledge.value?.bases_truncated ? '仅展示前 500 个库' : '私有文献库目录',
              },
              { id: 'document-total', label: '已收录资料', value: knowledge.value?.scope_total, unit: '份', note: '全部知识库文档' },
              { id: 'ready-total', label: 'READY 就绪资料', value: counts?.READY, unit: '份', note: '已可检索引用' },
            ].map((metric) => (
              <article key={metric.id}>
                <span>{metric.label}</span>
                <div>
                  <strong data-testid={metric.id}>{number(metric.value)}</strong>
                  <small>{metric.unit}</small>
                </div>
                <p>{metric.note}</p>
              </article>
            ))}
          </section>

          <section className="wall-panel wall-recent">
            <header>
              <div className="wall-recent-title">
                <h2>任务动态与来源状态</h2>
                <div className="wall-source-pills">
                  {tasks.value?.sources.map((source) => (
                    <span key={source.id} className="wall-source-pill">
                      <i className={`live-dot${source.availability !== 'AVAILABLE' ? ' warning' : ''}`} />
                      {source.label}
                    </span>
                  ))}
                </div>
              </div>
              <button type="button" onClick={() => setShowFullTasks((v) => !v)}>
                {showFullTasks ? '返回精简列表' : '展开完整任务筛选'}
              </button>
            </header>

            {showFullTasks ? (
              <TaskMonitor api={api} />
            ) : (
              <div className="wall-record-table">
                <div className="record-head">
                  <span>任务 / 当前步骤</span>
                  <span>状态</span>
                  <span>最近更新</span>
                </div>
                {tasks.value?.tasks.slice(0, 6).map((task) => {
                  const href = agentConversationHref(appLinks.agent, task);
                  return (
                    <div key={task.id} className="record-row">
                      <div>
                        <strong>{task.title || sourceNames[task.source_id]}</strong>
                        {task.project_title && (
                          <small>
                            {[task.project_title, task.conversation_title].filter(Boolean).join(' / ')}
                            {href && (
                              <>
                                {' '}
                                · <a href={href}>在 Agent 中打开 →</a>
                              </>
                            )}
                          </small>
                        )}
                        <small>{taskStage(task)}</small>
                      </div>
                      <span className="record-status control-status" data-status={task.status}>
                        {statusNames[task.status]}
                      </span>
                      <time>
                        {task.updated_at
                          ? new Date(task.updated_at).toLocaleString('zh-CN', {
                              timeZone: 'Asia/Shanghai',
                              hour12: false,
                            })
                          : '来源未提供'}
                      </time>
                    </div>
                  );
                })}
                {!tasks.value?.tasks.length && (
                  <div className="wall-empty">
                    {tasks.error ? '等待恢复任务数据' : '当前没有任务记录'}
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      ) : (
        <section className="wall-detail-view">
          {view === 'aidd' ? (
            <AiddAuditCenter api={api} />
          ) : view === 'compute' ? (
            <ComputeJobsCenter api={api} deployMode={auth.deployMode} currentUser={auth.user} />
          ) : view === 'knowledge' ? (
            <KnowledgeOperations api={api} />
          ) : view === 'evaluations' ? (
            <EvaluationCenter api={api} />
          ) : (
            <div className="wall-resources">
              <div className="wall-subswitch" role="group" aria-label="模型与用量切换">
                <button
                  type="button"
                  aria-pressed={resourceTab === 'models'}
                  onClick={() => {
                    setResourceTab('models');
                    window.history.replaceState(null, '', '#models');
                  }}
                >
                  模型与 API
                </button>
                <button
                  type="button"
                  aria-pressed={resourceTab === 'usage'}
                  onClick={() => {
                    setResourceTab('usage');
                    window.history.replaceState(null, '', '#usage');
                  }}
                >
                  用量与费用
                </button>
              </div>
              {resourceTab === 'models' ? <ModelCenter api={api} /> : <UsageCenter api={api} />}
            </div>
          )}
        </section>
      )}

      <footer className="wall-footer">
        <span>
          BIO-AGENT <b>多组学生信 + AIDD 科研工作台</b>
        </span>
        <span>确定性计算 · SHA-256 可溯源 · 人工审批门控</span>
      </footer>
    </main>
  );
}
