import { useEffect, useMemo, useRef, useState } from 'react';
import type { AiddPocket3D } from '../../api/aidd';

const ELEMENT_COLORS: Record<string, string> = {
  N: '#2563eb',
  O: '#dc2626',
  S: '#d97706',
  F: '#16a34a',
  CL: '#15803d',
  BR: '#9a3412',
  P: '#ea580c',
};

export function PocketViewer3D({
  pocket,
  busy,
  onUploadPdb,
  onResetDemo,
}: {
  pocket: AiddPocket3D | null;
  busy: boolean;
  onUploadPdb: (file: File) => void;
  onResetDemo: () => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const dragRef = useRef<{ active: boolean; lastX: number; lastY: number }>({
    active: false,
    lastX: 0,
    lastY: 0,
  });

  const [yaw, setYaw] = useState(0.55);
  const [pitch, setPitch] = useState(-0.32);
  const [zoom, setZoom] = useState(1.0);
  const [showHbonds, setShowHbonds] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [focusResidue, setFocusResidue] = useState<string>('');

  const center = useMemo(() => {
    if (!pocket || pocket.atoms.length === 0) return { x: 0, y: 0, z: 0, span: 12 };
    const ligAtoms = pocket.atoms.filter((a) => a.role === 'ligand');
    const basis = ligAtoms.length > 0 ? ligAtoms : pocket.atoms;
    const cx = basis.reduce((s, a) => s + a.x, 0) / basis.length;
    const cy = basis.reduce((s, a) => s + a.y, 0) / basis.length;
    const cz = basis.reduce((s, a) => s + a.z, 0) / basis.length;
    const maxR = Math.max(
      6,
      ...pocket.atoms.map((a) => Math.hypot(a.x - cx, a.y - cy, a.z - cz)),
    );
    return { x: cx, y: cy, z: cz, span: maxR };
  }, [pocket]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !pocket) return;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext('2d');
    } catch {
      return;
    }
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    // Subtle dark-slate scientific 3D viewport background
    const grad = ctx.createRadialGradient(w * 0.5, h * 0.45, 20, w * 0.5, h * 0.5, w * 0.65);
    grad.addColorStop(0, '#16222f');
    grad.addColorStop(1, '#0b131c');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    const cosY = Math.cos(yaw);
    const sinY = Math.sin(yaw);
    const cosP = Math.cos(pitch);
    const sinP = Math.sin(pitch);
    const scale = (Math.min(w, h) * 0.42 * zoom) / center.span;
    const cameraDist = center.span * 3.2;

    const projected = pocket.atoms.map((atom) => {
      const dx = atom.x - center.x;
      const dy = atom.y - center.y;
      const dz = atom.z - center.z;
      const rx = dx * cosY + dz * sinY;
      const rz1 = -dx * sinY + dz * cosY;
      const ry = dy * cosP - rz1 * sinP;
      const rz = dy * sinP + rz1 * cosP;
      const persp = cameraDist / Math.max(2, cameraDist - rz);
      return {
        atom,
        sx: w * 0.5 + rx * scale * persp,
        sy: h * 0.5 - ry * scale * persp,
        rz,
        persp,
      };
    });

    // Draw covalent bonds sorted back-to-front
    const sortedBonds = [...pocket.bonds].sort((a, b) => {
      const za = (projected[a[0]].rz + projected[a[1]].rz) * 0.5;
      const zb = (projected[b[0]].rz + projected[b[1]].rz) * 0.5;
      return za - zb;
    });

    for (const [i, j] of sortedBonds) {
      const pi = projected[i];
      const pj = projected[j];
      if (!pi || !pj) continue;
      const isLig = pi.atom.role === 'ligand';
      const isFocus =
        focusResidue !== '' &&
        (pi.atom.residue === focusResidue || pj.atom.residue === focusResidue);
      const isHallmark = Boolean(pi.atom.hallmark || pj.atom.hallmark);

      ctx.beginPath();
      ctx.moveTo(pi.sx, pi.sy);
      ctx.lineTo(pj.sx, pj.sy);
      if (isLig) {
        ctx.strokeStyle = '#34d399';
        ctx.lineWidth = Math.max(2.2, 2.8 * pi.persp);
      } else if (isFocus) {
        ctx.strokeStyle = '#fbbf24';
        ctx.lineWidth = 2.5;
      } else if (isHallmark) {
        ctx.strokeStyle = 'rgba(94, 234, 212, 0.72)';
        ctx.lineWidth = 1.6;
      } else {
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.26)';
        ctx.lineWidth = 1.0;
      }
      ctx.stroke();
    }

    // Draw polar H-bond contacts (< 3.5 A)
    if (showHbonds) {
      ctx.save();
      ctx.setLineDash([5, 4]);
      for (const c of pocket.polar_contacts) {
        const pp = projected[c.protein_atom];
        const pl = projected[c.ligand_atom];
        if (!pp || !pl) continue;
        const highlighted = !focusResidue || c.protein_residue === focusResidue;
        ctx.beginPath();
        ctx.moveTo(pp.sx, pp.sy);
        ctx.lineTo(pl.sx, pl.sy);
        ctx.strokeStyle = highlighted ? '#fbbf24' : 'rgba(251, 191, 36, 0.28)';
        ctx.lineWidth = highlighted ? 1.8 : 1.1;
        ctx.stroke();

        if (highlighted) {
          const mx = (pp.sx + pl.sx) * 0.5;
          const my = (pp.sy + pl.sy) * 0.5;
          ctx.fillStyle = '#fde68a';
          ctx.font = '600 11px ui-monospace, SFMono-Regular, Consolas, monospace';
          ctx.fillText(`${c.distance.toFixed(2)}Å`, mx + 4, my - 3);
        }
      }
      ctx.restore();
    }

    // Draw atoms sorted back-to-front
    const sortedAtoms = [...projected].sort((a, b) => a.rz - b.rz);
    const labeledResidues = new Set<string>();

    for (const p of sortedAtoms) {
      const { atom, sx, sy, persp } = p;
      const isLig = atom.role === 'ligand';
      const isFocus = focusResidue !== '' && atom.residue === focusResidue;
      const elemColor = ELEMENT_COLORS[atom.element];

      let radius = isLig ? 4.3 * persp : atom.hallmark ? 2.8 * persp : 1.7 * persp;
      if (isFocus) radius = 4.2 * persp;

      ctx.beginPath();
      ctx.arc(sx, sy, Math.max(1.3, radius), 0, Math.PI * 2);
      if (isLig) {
        ctx.fillStyle = elemColor ?? '#10b981';
      } else if (isFocus) {
        ctx.fillStyle = elemColor ?? '#fbbf24';
      } else if (atom.hallmark) {
        ctx.fillStyle = elemColor ?? '#5eead4';
      } else {
        ctx.fillStyle = 'rgba(148, 163, 184, 0.35)';
      }
      ctx.fill();

      if (
        showLabels &&
        atom.role === 'protein' &&
        (atom.hallmark || isFocus) &&
        (atom.name === 'CA' || !labeledResidues.has(atom.residue)) &&
        !labeledResidues.has(atom.residue)
      ) {
        labeledResidues.add(atom.residue);
        ctx.fillStyle = isFocus ? '#fef08a' : '#ccfbf1';
        ctx.font = '700 11.5px Inter, "Segoe UI", sans-serif';
        ctx.fillText(atom.residue, sx + 6, sy - 5);
      }
    }
  }, [pocket, center, yaw, pitch, zoom, showHbonds, showLabels, focusResidue]);

  if (!pocket) {
    return (
      <div className="aidd-callout">
        <strong>正在载入 3D 蛋白结合口袋坐标…</strong>
      </div>
    );
  }

  return (
    <div className="aidd-pocket-shell">
      <div className="aidd-pocket-toolbar">
        <div>
          <strong>
            {pocket.pdb_id} · {pocket.title}
          </strong>
          <small>{pocket.provenance}</small>
        </div>
        <div className="aidd-pocket-controls">
          <label className="aidd-pocket-toggle">
            <input
              type="checkbox"
              checked={showHbonds}
              onChange={(e) => setShowHbonds(e.target.checked)}
            />
            极性氢键虚线 ({pocket.polar_contacts.length})
          </label>
          <label className="aidd-pocket-toggle">
            <input
              type="checkbox"
              checked={showLabels}
              onChange={(e) => setShowLabels(e.target.checked)}
            />
            关键残基标签
          </label>
          <button type="button" onClick={() => setZoom((z) => Math.min(2.6, +(z + 0.2).toFixed(2)))}>
            放大 +
          </button>
          <button type="button" onClick={() => setZoom((z) => Math.max(0.55, +(z - 0.2).toFixed(2)))}>
            缩小 −
          </button>
          <button
            type="button"
            onClick={() => {
              setYaw(0.55);
              setPitch(-0.32);
              setZoom(1.0);
              setFocusResidue('');
            }}
          >
            重置视角
          </button>
        </div>
      </div>

      <div className="aidd-pocket-grid">
        <div className="aidd-pocket-canvas-wrap">
          <canvas
            ref={canvasRef}
            width={680}
            height={420}
            className="aidd-pocket-canvas"
            aria-label="3D 蛋白-配体结合口袋交互画布"
            onMouseDown={(e) => {
              dragRef.current = { active: true, lastX: e.clientX, lastY: e.clientY };
            }}
            onMouseMove={(e) => {
              if (!dragRef.current.active) return;
              const dx = e.clientX - dragRef.current.lastX;
              const dy = e.clientY - dragRef.current.lastY;
              dragRef.current.lastX = e.clientX;
              dragRef.current.lastY = e.clientY;
              setYaw((y) => y + dx * 0.01);
              setPitch((p) => Math.max(-1.45, Math.min(1.45, p + dy * 0.01)));
            }}
            onMouseUp={() => {
              dragRef.current.active = false;
            }}
            onMouseLeave={() => {
              dragRef.current.active = false;
            }}
          />
          <div className="aidd-pocket-legend">
            <span><i style={{ background: '#10b981' }} />配体 ({pocket.ligand_resname}, {pocket.summary.ligand_atoms} 重原子)</span>
            <span><i style={{ background: '#5eead4' }} />关键口袋残基</span>
            <span><i style={{ background: '#fbbf24' }} />极性接触 ≤ 3.5 Å</span>
            <span>鼠标拖拽旋转 3D 视角</span>
          </div>
        </div>

        <aside className="aidd-pocket-side">
          <div className="aidd-pocket-box">
            <h4>口袋残基快速聚焦</h4>
            <div className="aidd-flag-list">
              <button
                type="button"
                className={`aidd-pill ${focusResidue === '' ? 'is-active' : ''}`}
                onClick={() => setFocusResidue('')}
              >
                全部 ({pocket.summary.pocket_residues})
              </button>
              {pocket.hallmark_residues.map((res) => (
                <button
                  key={res}
                  type="button"
                  className={`aidd-pill ${focusResidue === res ? 'is-active' : ''}`}
                  onClick={() => setFocusResidue((cur) => (cur === res ? '' : res))}
                >
                  {res}
                </button>
              ))}
            </div>
          </div>

          <div className="aidd-pocket-box">
            <h4>实测极性接触 / 氢键候选 (≤ 3.5 Å)</h4>
            {pocket.polar_contacts.length === 0 ? (
              <p className="aidd-pocket-note">未检测到 3.5 Å 内极性重原子接触。</p>
            ) : (
              <ul className="aidd-contact-list">
                {pocket.polar_contacts.map((c, idx) => (
                  <li
                    key={`${c.protein_residue}-${c.protein_atom_name}-${c.ligand_atom_name}-${idx}`}
                    onClick={() => setFocusResidue(c.protein_residue)}
                  >
                    <span>
                      <strong>{c.protein_residue}</strong>.{c.protein_atom_name} ↔ {pocket.ligand_resname}.{c.ligand_atom_name}
                    </span>
                    <code>{c.distance.toFixed(2)} Å</code>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="aidd-pocket-box">
            <h4>上传自定义复合物 (.pdb)</h4>
            <input
              type="file"
              accept=".pdb,chemical/x-pdb,text/plain"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onUploadPdb(file);
              }}
            />
            {pocket.pdb_id !== '1IEP' && (
              <button type="button" className="tw-btn-ghost" onClick={onResetDemo}>
                恢复 1IEP 共晶口袋
              </button>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
