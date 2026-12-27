import { useState, type ReactNode } from 'react';
import './tool-workbench.css';

export interface OutputTabSpec {
  id: string;
  label: string;
  content: ReactNode;
}

export interface ToolWorkbenchProps {
  overline: string;
  title: string;
  subtitle: string;
  runBadge?: string | null;
  aboutContent: ReactNode;
  inputPane: ReactNode;
  advancedPane?: ReactNode;
  outputTabs: OutputTabSpec[];
  emptyOutput?: ReactNode;
  hasResult: boolean;
  busy: boolean;
  runLabel?: string;
  exampleLabel?: string;
  onRun?: () => void;
  onReset?: () => void;
  onTryExample: () => void;
  onAskAgent?: () => void;
  headerExtra?: ReactNode;
}

/**
 * Generic Vecura-style split-pane dry-lab tool workbench shell.
 * Designed for reuse across AIDD tools and future omics tools (DESeq2, ORA, Seurat).
 */
export function ToolWorkbench({
  overline,
  title,
  subtitle,
  runBadge,
  aboutContent,
  inputPane,
  advancedPane,
  outputTabs,
  emptyOutput,
  hasResult,
  busy,
  runLabel = '运行确定性计算',
  exampleLabel = '免费试用示例',
  onRun,
  onReset,
  onTryExample,
  onAskAgent,
  headerExtra,
}: ToolWorkbenchProps) {
  const [formTab, setFormTab] = useState<'input' | 'advanced'>('input');
  const [activeOutTab, setActiveOutTab] = useState<string>(outputTabs[0]?.id ?? 'analysis');
  const [showAbout, setShowAbout] = useState(false);

  const resolvedOutTab =
    outputTabs.find((tab) => tab.id === activeOutTab) ?? outputTabs[0] ?? null;

  return (
    <section className="tw-shell" aria-label={title}>
      <header className="tw-header">
        <div className="tw-header-copy">
          <span className="tw-overline">{overline}</span>
          <div className="tw-title-row">
            <h2>{title}</h2>
            {runBadge && <span className="tw-run-badge">{runBadge}</span>}
          </div>
          <p>{subtitle}</p>
        </div>
        <div className="tw-header-actions">
          {headerExtra}
          <button
            type="button"
            className={`tw-btn-ghost ${showAbout ? 'is-active' : ''}`}
            aria-expanded={showAbout}
            onClick={() => setShowAbout((v) => !v)}
          >
            关于与证据边界
          </button>
          {onAskAgent && (
            <button
              type="button"
              className="tw-btn-agent"
              disabled={!hasResult || busy}
              onClick={onAskAgent}
            >
              带着当前结果问智能体
            </button>
          )}
        </div>
      </header>

      {showAbout && (
        <aside className="tw-about-drawer" aria-label="工具原理与证据边界">
          <div className="tw-about-head">
            <strong>工具契约、原理与证据边界</strong>
            <button type="button" onClick={() => setShowAbout(false)}>
              收起
            </button>
          </div>
          <div className="tw-about-body">{aboutContent}</div>
        </aside>
      )}

      <div className="tw-split">
        {/* Left Pane: Input / Advanced Form */}
        <div className="tw-left-pane">
          <div className="tw-pane-tabs" role="tablist" aria-label="参数面板切换">
            <button
              type="button"
              role="tab"
              aria-selected={formTab === 'input'}
              onClick={() => setFormTab('input')}
            >
              Input
            </button>
            {advancedPane && (
              <button
                type="button"
                role="tab"
                aria-selected={formTab === 'advanced'}
                onClick={() => setFormTab('advanced')}
              >
                Advanced
              </button>
            )}
          </div>

          <div className="tw-form-body">
            {formTab === 'input' ? inputPane : advancedPane}
          </div>

          <footer className="tw-form-footer">
            <button
              type="button"
              className="tw-btn-secondary"
              disabled={busy}
              onClick={onTryExample}
            >
              {exampleLabel}
            </button>
            <div className="tw-footer-right">
              {onReset && (
                <button
                  type="button"
                  className="tw-btn-ghost"
                  disabled={busy}
                  onClick={onReset}
                >
                  Reset
                </button>
              )}
              {onRun && (
                <button
                  type="button"
                  className="tw-btn-primary"
                  disabled={busy}
                  onClick={onRun}
                >
                  {busy ? '计算中…' : runLabel}
                </button>
              )}
            </div>
          </footer>
        </div>

        {/* Right Pane: Multi-Tab Output Workspace */}
        <div className="tw-right-pane">
          {!hasResult ? (
            <div className="tw-empty-output">
              {emptyOutput ?? (
                <>
                  <h3>尚未运行本次分析</h3>
                  <p>在左侧上传自定义 CSV / 粘贴输入后点击运行，或直接点击下方按钮载入已核实示例。</p>
                </>
              )}
              <button
                type="button"
                className="tw-btn-primary"
                disabled={busy}
                onClick={onTryExample}
              >
                {busy ? '加载中…' : '立即载入示例结果'}
              </button>
            </div>
          ) : (
            <>
              <div className="tw-pane-tabs" role="tablist" aria-label="输出视图切换">
                {outputTabs.map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={resolvedOutTab?.id === tab.id}
                    onClick={() => setActiveOutTab(tab.id)}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              <div className="tw-output-body">{resolvedOutTab?.content}</div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
