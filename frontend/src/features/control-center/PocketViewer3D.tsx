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

function hasWebGL(): boolean {
  try {
    const c = document.createElement('canvas');
    return Boolean(c.getContext('webgl2') || c.getContext('webgl'));
  } catch {
    return false;
  }
}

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
  const glContainerRef = useRef<HTMLDivElement | null>(null);
  const glViewerRef = useRef<{
    clear?: () => void;
    zoomTo?: (sel?: object, duration?: number) => void;
    pngURI?: () => string;
    render?: () => void;
  } | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const dragRef = useRef<{ active: boolean; lastX: number; lastY: number }>({
    active: false,
    lastX: 0,
    lastY: 0,
  });

  const [useWebgl, setUseWebgl] = useState(false);
  const [showCartoon, setShowCartoon] = useState(true);
  const [showSurface, setShowSurface] = useState(false);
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

  // Industrial WebGL 3Dmol.js rendering when pdb_text & WebGL are available
  useEffect(() => {
    if (!pocket?.pdb_text || !glContainerRef.current || !hasWebGL()) {
      setUseWebgl(false);
      return;
    }
    let cancelled = false;
    void import('3dmol')
      .then((mod) => {
        if (cancelled || !glContainerRef.current) return;
        const $3Dmol = (mod.default ?? mod) as unknown as {
          createViewer: (el: HTMLElement, cfg: Record<string, unknown>) => {
            addModel: (data: string, fmt: string) => void;
            setStyle: (sel: object, style: object) => void;
            addSurface: (type: number, style: object, sel: object) => void;
            addCylinder: (spec: object) => void;
            addLabel: (text: string, opts: object) => void;
            zoomTo: (sel?: object, duration?: number) => void;
            render: () => void;
            clear: () => void;
            pngURI: () => string;
          };
          SurfaceType?: { VDW?: number };
        };
        glContainerRef.current.innerHTML = '';
        const viewer = $3Dmol.createViewer(glContainerRef.current, {
          backgroundColor: '#0b131c',
        });
        viewer.addModel(pocket.pdb_text!, 'pdb');
        viewer.setStyle(
          { hetflag: false },
          showCartoon
            ? {
                cartoon: { color: '#64748b', opacity: 0.85 },
                stick: { radius: 0.1, color: '#94a3b8', opacity: 0.55 },
              }
            : { stick: { radius: 0.11, color: '#94a3b8' } },
        );
        // Highlight hallmark or focused residues
        const focusNum = focusResidue ? Number(focusResidue.replace(/^\D+/, '')) : NaN;
        if (!Number.isNaN(focusNum)) {
          viewer.setStyle(
            { hetflag: false, resi: focusNum },
            { stick: { radius: 0.2, colorscheme: 'orangeCarbon' } },
          );
        } else {
          for (const hr of pocket.hallmark_residues) {
            const num = Number(hr.replace(/^\D+/, ''));
            if (!Number.isNaN(num)) {
              viewer.setStyle(
                { hetflag: false, resi: num },
                { stick: { radius: 0.16, colorscheme: 'cyanCarbon' } },
              );
            }
          }
        }
        // Ligand vibrant green stick + ball-and-stick
        viewer.setStyle(
          { hetflag: true },
          {
            stick: { radius: 0.22, colorscheme: 'greenCarbon' },
            sphere: { scale: 0.26, colorscheme: 'greenCarbon' },
          },
        );
        if (showSurface) {
          viewer.addSurface(
            $3Dmol.SurfaceType?.VDW ?? 1,
            { opacity: 0.22, color: '#0f766e' },
            { hetflag: false },
          );
        }
        if (showHbonds) {
          for (const c of pocket.polar_contacts) {
            const pa = pocket.atoms[c.protein_atom];
            const la = pocket.atoms[c.ligand_atom];
            if (!pa || !la) continue;
            viewer.addCylinder({
              start: { x: pa.x, y: pa.y, z: pa.z },
              end: { x: la.x, y: la.y, z: la.z },
              radius: 0.06,
              color: '#fbbf24',
              dashed: true,
              dashLength: 0.22,
              gapLength: 0.16,
            });
            if (showLabels) {
              viewer.addLabel(`${c.distance.toFixed(2)} Å`, {
                position: {
                  x: (pa.x + la.x) * 0.5,
                  y: (pa.y + la.y) * 0.5,
                  z: (pa.z + la.z) * 0.5,
                },
                fontSize: 10,
                fontColor: '#fef08a',
                backgroundColor: 'rgba(11,19,28,0.75)',
                backgroundOpacity: 0.75,
              });
            }
          }
        }
        if (showLabels) {
          const seen = new Set<string>();
          for (const atom of pocket.atoms) {
            if (atom.role !== 'protein' || seen.has(atom.residue)) continue;
            if (!atom.hallmark && atom.residue !== focusResidue) continue;
            seen.add(atom.residue);
            viewer.addLabel(atom.residue, {
              position: { x: atom.x, y: atom.y, z: atom.z },
              fontSize: 11,
              fontColor: atom.residue === focusResidue ? '#fde047' : '#99f6e4',
              backgroundColor: 'rgba(11,19,28,0.72)',
              backgroundOpacity: 0.72,
            });
          }
        }
        if (!Number.isNaN(focusNum)) {
          viewer.zoomTo({ resi: focusNum }, 250);
        } else {
          viewer.zoomTo({ hetflag: true }, 200);
        }
        viewer.render();
        glViewerRef.current = viewer;
        setUseWebgl(true);
      })
      .catch(() => {
        if (!cancelled) setUseWebgl(false);
      });
    return () => {
      cancelled = true;
    };
  }, [pocket, showCartoon, showSurface, showHbonds, showLabels, focusResidue]);

  // Deterministic 2D-projected Canvas fallback (used in headless/non-WebGL environments)
  useEffect(() => {
    if (useWebgl) return;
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
        ctx.strokeStyle = '#10b981';
        ctx.lineWidth = 3.0 * ((pi.persp + pj.persp) * 0.5);
      } else if (isFocus) {
        ctx.strokeStyle = '#f59e0b';
        ctx.lineWidth = 2.4;
      } else if (isHallmark) {
        ctx.strokeStyle = 'rgba(94, 234, 212, 0.72)';
        ctx.lineWidth = 1.6;
      } else {
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.34)';
        ctx.lineWidth = 1.05;
      }
      ctx.stroke();
    }

    if (showHbonds) {
      ctx.save();
      ctx.setLineDash([5, 4]);
      ctx.lineWidth = 1.8;
      ctx.strokeStyle = '#fbbf24';
      for (const c of pocket.polar_contacts) {
        const pa = projected[c.protein_atom];
        const la = projected[c.ligand_atom];
        if (!pa || !la) continue;
        ctx.beginPath();
        ctx.moveTo(pa.sx, pa.sy);
        ctx.lineTo(la.sx, la.sy);
        ctx.stroke();
      }
      ctx.restore();
    }

    const sortedAtoms = [...projected].sort((a, b) => a.rz - b.rz);
    for (const p of sortedAtoms) {
      const isLig = p.atom.role === 'ligand';
      const elemColor = ELEMENT_COLORS[p.atom.element];
      const radius = (isLig ? 4.4 : p.atom.hallmark ? 2.6 : 1.7) * p.persp;
      ctx.beginPath();
      ctx.arc(p.sx, p.sy, Math.max(1.2, radius), 0, Math.PI * 2);
      ctx.fillStyle = elemColor ?? (isLig ? '#34d399' : '#cbd5e1');
      ctx.fill();
    }
  }, [useWebgl, pocket, center, yaw, pitch, zoom, showHbonds, showLabels, focusResidue]);

  const handleExportPng = () => {
    const uri = useWebgl
      ? glViewerRef.current?.pngURI?.()
      : canvasRef.current?.toDataURL('image/png');
    if (!uri) return;
    const link = document.createElement('a');
    link.href = uri;
    link.download = `${pocket?.pdb_id ?? 'pocket'}_3d.png`;
    link.click();
  };

  if (!pocket) {
    return (
      <div className="aidd-pocket-empty">
        <p>正在加载 RCSB PDB 1IEP（ABL1 + Imatinib）三维结合口袋…</p>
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
          <p className="aidd-pocket-prov">
            {useWebgl ? 'WebGL 3Dmol.js 渲染 · ' : ''}
            {pocket.provenance}
          </p>
        </div>
        <div className="aidd-pocket-controls">
          {useWebgl ? (
            <>
              <label className="aidd-pocket-toggle">
                <input
                  type="checkbox"
                  checked={showCartoon}
                  onChange={(e) => setShowCartoon(e.target.checked)}
                />
                蛋白飘带 Cartoon
              </label>
              <label className="aidd-pocket-toggle">
                <input
                  type="checkbox"
                  checked={showSurface}
                  onChange={(e) => setShowSurface(e.target.checked)}
                />
                口袋表面 Surface
              </label>
            </>
          ) : null}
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
          {!useWebgl ? (
            <>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(2.6, +(z + 0.2).toFixed(2)))}
              >
                放大 +
              </button>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(0.55, +(z - 0.2).toFixed(2)))}
              >
                缩小 −
              </button>
            </>
          ) : null}
          <button
            type="button"
            onClick={() => {
              setYaw(0.55);
              setPitch(-0.32);
              setZoom(1.0);
              setFocusResidue('');
              glViewerRef.current?.zoomTo?.({ hetflag: true }, 200);
            }}
          >
            重置视角
          </button>
          <button type="button" onClick={handleExportPng}>
            导出 PNG
          </button>
        </div>
      </div>

      <div className="aidd-pocket-grid">
        <div className="aidd-pocket-canvas-wrap">
          <div
            ref={glContainerRef}
            className="aidd-pocket-webgl"
            style={{
              display: useWebgl ? 'block' : 'none',
              width: '100%',
              height: '380px',
              position: 'relative',
              borderRadius: '10px',
              overflow: 'hidden',
            }}
            aria-label="3Dmol.js WebGL 蛋白-配体结合口袋视图"
          />
          {!useWebgl ? (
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
          ) : null}
          <div className="aidd-pocket-legend">
            <span>
              <i style={{ background: '#10b981' }} />
              配体 ({pocket.ligand_resname}, {pocket.summary.ligand_atoms} 重原子)
            </span>
            <span>
              <i style={{ background: '#5eead4' }} />
              关键口袋残基
            </span>
            <span>
              <i style={{ background: '#fbbf24' }} />
              极性接触 ≤ 3.5 Å
            </span>
            <span>鼠标拖拽旋转 · 滚轮缩放</span>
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
                      <strong>{c.protein_residue}</strong>.{c.protein_atom_name} ↔{' '}
                      {pocket.ligand_resname}.{c.ligand_atom_name}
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
