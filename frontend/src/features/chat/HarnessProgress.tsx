import type { WorkbenchEvent } from '../../api/events';
import type { ReactNode } from 'react';

export function HarnessProgress({ events, turnId, children }: { events: WorkbenchEvent[]; turnId: string; children?: ReactNode }) {
  const stages = new Map<string, WorkbenchEvent>();
  for (const event of [...events].sort((a, b) => a.seq - b.seq)) {
    const p = event.payload;
    if (!event.kind.startsWith('harness.') || p.turn_id !== turnId) continue;
    const kind = event.kind.split('.')[1];
    stages.set(`${kind}:${String(p.step_id)}:${String(p.call_id ?? '')}`, event);
  }
  if (!stages.size && !children) return null;
  return <details className="run-trace"><summary>运行轨迹</summary><section className="turn-status" aria-label="回答处理进度">{children}<ol>
    {[...stages].map(([key, event]) => {
      const p = event.payload;
      const label = event.kind.includes('.review.')
        ? p.phase === 'initial' ? p.status === 'rejected' ? '初审发现待修订项' : '初审已完成'
          : p.status === 'rejected' ? '事实审查未通过，显示权威摘要与未解决项'
          : p.status === 'checked_facts' ? `已核对 ${Number(p.checked_facts) || 0} 项事实`
          : '回答已整理'
        : event.kind.includes('.tool.') ? `工具 ${String(p.tool ?? '')} · ${event.kind.endsWith('started') ? '处理中' : p.status === 'WAITING' ? '等待确认' : p.status === 'SUCCEEDED' ? '已完成' : '已停止'}`
        : event.kind.endsWith('started') ? '正在处理请求' : p.status === 'FAILED' ? '模型请求已停止' : '模型响应已返回';
      return <li key={key}>{label}{p.unverified_interpretation === true && <small> · 解释未验证</small>}</li>;
    })}
  </ol></section></details>;
}
