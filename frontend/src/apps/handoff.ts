import { appLinks } from './links';

const HANDOFF_KEY = 'bioagent.workbench.handoff';

export interface AgentHandoffPayload {
  runId: string;
  toolName: string;
  mode: string;
  summary: string;
  evidenceBoundary: string;
  manifestUrl?: string;
}

export function buildHandoffPrompt(payload: AgentHandoffPayload): string {
  const lines = [
    `请基于已完成的确定性干实验运行结果（run_id: ${payload.runId}，工具: ${payload.toolName}，模式: ${payload.mode}）继续分析并制定下一步研究计划：`,
    '',
    `【核心摘要】${payload.summary}`,
    `【证据边界（请严格遵守，不得夸大）】${payload.evidenceBoundary}`,
  ];
  if (payload.manifestUrl) {
    lines.push(`【SHA-256 产物清单】${payload.manifestUrl}`);
  }
  lines.push('', '请指出当前结果中的关键风险、值得优先跟进的候选或验证步骤，并说明下一步建议调用的工具与参数。');
  return lines.join('\n');
}

export function handoffResultToAgent(payload: AgentHandoffPayload): void {
  try {
    sessionStorage.setItem(HANDOFF_KEY, JSON.stringify(payload));
  } catch {
    // Ignore storage quota errors in restricted environments.
  }
  window.location.assign(`${appLinks.agent}?handoff=1`);
}

export function consumeAgentHandoff(): AgentHandoffPayload | null {
  try {
    const raw = sessionStorage.getItem(HANDOFF_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(HANDOFF_KEY);
    const parsed = JSON.parse(raw) as Partial<AgentHandoffPayload>;
    if (!parsed.runId || !parsed.toolName || !parsed.summary) return null;
    return {
      runId: String(parsed.runId),
      toolName: String(parsed.toolName),
      mode: String(parsed.mode ?? 'deterministic'),
      summary: String(parsed.summary),
      evidenceBoundary: String(parsed.evidenceBoundary ?? ''),
      manifestUrl: parsed.manifestUrl ? String(parsed.manifestUrl) : undefined,
    };
  } catch {
    return null;
  }
}
