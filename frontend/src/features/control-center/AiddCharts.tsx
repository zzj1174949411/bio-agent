import type {
  AiddMdComplexRow,
  AiddSourceBiasRow,
  AiddSplitMetricRow,
} from '../../api/aidd';

/** Grouped bar chart comparing OOF MAE across Random / Scaffold / Source splits. */
export function SplitInversionChart({ rows }: { rows: AiddSplitMetricRow[] }) {
  const splits = Array.from(new Set(rows.map((r) => r.split)));
  const models = Array.from(new Set(rows.map((r) => r.model)));
  const maxMae = Math.max(0.5, ...rows.map((r) => r.mae));
  const colors = ['#0f766e', '#0284c7', '#d97706', '#7c3aed', '#dc2626'];

  const groupWidth = 170;
  const width = Math.max(460, splits.length * groupWidth + 80);
  const height = 220;
  const chartBottom = 175;
  const chartHeight = 135;

  return (
    <div className="aidd-chart-card">
      <div className="aidd-chart-head">
        <strong>各划分方式 OOF MAE 对比（越低越好）</strong>
        <div className="aidd-chart-legend">
          {models.map((m, idx) => (
            <span key={m}>
              <i style={{ background: colors[idx % colors.length] }} />
              {m}
            </span>
          ))}
        </div>
      </div>
      <div className="aidd-chart-scroll">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="模型划分 OOF MAE 对比柱状图">
          <line x1="44" y1={chartBottom} x2={width - 16} y2={chartBottom} stroke="#cbd5e1" />
          {[0, 0.5, 1.0].map((frac) => {
            const val = maxMae * frac;
            const y = chartBottom - frac * chartHeight;
            return (
              <g key={frac}>
                <line x1="44" y1={y} x2={width - 16} y2={y} stroke="#eef2f6" strokeDasharray="3 3" />
                <text x="38" y={y + 4} textAnchor="end" fontSize="11" fill="#64748b">
                  {val.toFixed(2)}
                </text>
              </g>
            );
          })}
          {splits.map((split, sIdx) => {
            const x0 = 60 + sIdx * groupWidth;
            const barW = Math.min(28, Math.floor((groupWidth - 36) / Math.max(1, models.length)));
            return (
              <g key={split}>
                {models.map((model, mIdx) => {
                  const found = rows.find((r) => r.split === split && r.model === model);
                  if (!found) return null;
                  const h = (found.mae / maxMae) * chartHeight;
                  const x = x0 + mIdx * (barW + 4);
                  const y = chartBottom - h;
                  return (
                    <g key={model}>
                      <rect
                        x={x}
                        y={y}
                        width={barW}
                        height={Math.max(2, h)}
                        rx="4"
                        fill={colors[mIdx % colors.length]}
                      />
                      <text
                        x={x + barW / 2}
                        y={y - 4}
                        textAnchor="middle"
                        fontSize="10"
                        fill="#334155"
                      >
                        {found.mae.toFixed(2)}
                      </text>
                    </g>
                  );
                })}
                <text
                  x={x0 + (models.length * (barW + 4)) / 2}
                  y={chartBottom + 20}
                  textAnchor="middle"
                  fontSize="12"
                  fontWeight="600"
                  fill="#0f172a"
                >
                  {split}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

/** Horizontal bars showing |Bias|/MAE ratio for top high-error source groups. */
export function SourceBiasBarChart({ groups }: { groups: AiddSourceBiasRow[] }) {
  if (groups.length === 0) return null;
  return (
    <div className="aidd-chart-card">
      <div className="aidd-chart-head">
        <strong>高误差 Source 组 |Bias|/MAE 占比（含挑选偏差提示）</strong>
      </div>
      <div className="aidd-hbar-list">
        {groups.map((g) => {
          const pct = Math.min(100, Math.round(g.bias_to_mae_ratio * 100));
          return (
            <div key={`${g.source_group}-${g.model}`} className="aidd-hbar-row">
              <span className="aidd-hbar-label">
                Group {g.source_group} (n={g.n})
              </span>
              <div className="aidd-hbar-track">
                <div className="aidd-hbar-fill" style={{ width: `${pct}%` }} />
              </div>
              <span className="aidd-hbar-val">
                {pct}% · MAE {g.mae.toFixed(2)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Grouped bar chart comparing MM-GBSA ΔVDW, Net Polar (ΔEEL+ΔEGB), and ΔG_bind. */
export function MdEnergyChart({ complexes }: { complexes: AiddMdComplexRow[] }) {
  if (complexes.length === 0) return null;
  const maxAbs = Math.max(
    30,
    ...complexes.flatMap((c) => [Math.abs(c.dvdw), Math.abs(c.net_polar_kcal), Math.abs(c.dg_bind)]),
  );
  const groupW = 165;
  const width = Math.max(460, complexes.length * groupW + 70);
  const height = 220;
  const zeroY = 82;
  const posScale = 52 / maxAbs;
  const negScale = 105 / maxAbs;

  return (
    <div className="aidd-chart-card">
      <div className="aidd-chart-head">
        <strong>MM-GBSA 能量分解对比（kcal/mol，越负越有利；正值为极性去溶剂化惩罚）</strong>
        <div className="aidd-chart-legend">
          <span><i style={{ background: '#0284c7' }} />ΔVDW</span>
          <span><i style={{ background: '#dc2626' }} />Net Polar</span>
          <span><i style={{ background: '#0f766e' }} />ΔG_bind</span>
        </div>
      </div>
      <div className="aidd-chart-scroll">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="MM-GBSA 能量分解对比图">
          <line x1="44" y1={zeroY} x2={width - 16} y2={zeroY} stroke="#94a3b8" />
          <text x="38" y={zeroY + 4} textAnchor="end" fontSize="11" fill="#64748b">0</text>
          {complexes.map((c, idx) => {
            const x0 = 60 + idx * groupW;
            const bars = [
              { label: 'vdW', value: c.dvdw, color: '#0284c7' },
              { label: 'Polar', value: c.net_polar_kcal, color: '#dc2626' },
              { label: 'dG', value: c.dg_bind, color: '#0f766e' },
            ];
            return (
              <g key={c.complex_id}>
                {bars.map((b, bIdx) => {
                  const x = x0 + bIdx * 38;
                  const isPos = b.value >= 0;
                  const h = Math.max(3, Math.abs(b.value) * (isPos ? posScale : negScale));
                  const y = isPos ? zeroY - h : zeroY;
                  return (
                    <g key={b.label}>
                      <rect x={x} y={y} width="28" height={h} rx="4" fill={b.color} />
                      <text
                        x={x + 14}
                        y={isPos ? y - 4 : y + h + 12}
                        textAnchor="middle"
                        fontSize="10"
                        fill="#334155"
                      >
                        {b.value > 0 ? `+${b.value.toFixed(1)}` : b.value.toFixed(1)}
                      </text>
                    </g>
                  );
                })}
                <text x={x0 + 52} y={height - 6} textAnchor="middle" fontSize="12" fontWeight="600" fill="#0f172a">
                  {c.complex_id}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
