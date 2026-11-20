import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiClient, ApiError } from "../../api/client";
import { accessFailure } from "../../api/ownerSession";
import type { ResearchKind, ResearchRun, ResearchStatus } from "../../api/research";
import "./research.css";

const METHODS: Record<ResearchKind, string> = {
  edger: "Bulk RNA-seq · edgeR",
  "limma-voom": "Bulk RNA-seq · limma-voom",
  batch: "独立批次校正 · limma",
  pathway: "独立通路富集 · ORA",
  scrna: "单细胞 RNA-seq · Seurat",
};
const STATUS: Record<ResearchStatus, string> = {
  AWAITING_APPROVAL: "待审批",
  QUEUED: "排队中",
  RUNNING: "R 正在计算",
  COMPLETED: "计算完成",
  FAILED: "计算失败",
  INTERRUPTED: "运行中断",
};
const LABELS: Record<string, string> = {
  factor: "分组列", numerator: "比较组", denominator: "对照组", batch: "批次列",
  alpha: "FDR 阈值", seed: "随机种子", min_genes: "每细胞最少基因数",
  max_mito_pct: "线粒体比例上限（%）", resolution: "聚类分辨率",
  counts: "基因计数矩阵", metadata: "样本信息表", gene_sets: "GMT 基因集", statistics: "差异统计表",
  matrix: "matrix.mtx", features: "features.tsv", barcodes: "barcodes.tsv",
  input_cells: "输入细胞", retained_cells: "保留细胞", clusters: "聚类数",
  tested_genes: "受检基因", input_genes: "输入基因", samples: "样本数",
  retained_genes: "保留基因", batches: "批次数",
  marker_rows: "标记基因结果行", mitochondrial_genes_found: "匹配的线粒体基因",
  significant_up: "显著上调基因", significant_down: "显著下调基因",
  universe: "背景基因", pathways: "受检通路", pathway_hits: "显著富集结果",
};
const ERRORS: Record<string, string> = {
  RESEARCH_PLAN_INVALID: "参数无效，请核对分组、批次和阈值。",
  RESEARCH_UPLOADS_INVALID: "请按所选方法检查必需的输入文件。",
  RESEARCH_UPLOAD_SIZE: "输入文件为空或总大小超过 32 MiB。",
  RESEARCH_UPLOAD_TOO_LARGE: "上传总大小超过 32 MiB。",
  REQUEST_TOO_LARGE: "上传总大小超过 32 MiB。",
  RESEARCH_INPUT_INVALID: "表格格式不匹配，请检查列名、ID 和数值。",
  RESEARCH_COUNTS_REQUIRED: "需要非负整数的原始基因计数。",
  RESEARCH_TWO_GROUPS_REQUIRED: "分组列只能含所选两组，每组至少两个样本。",
  RESEARCH_CONFOUNDED_DESIGN: "分组与批次无法区分，或没有剩余自由度。请检查实验设计。",
  RESEARCH_BATCH_MISSING: "批次列必须存在、无空值并包含至少两个批次。",
  RESEARCH_TOO_FEW_GENES: "过滤后基因过少，无法拟合模型。",
  RESEARCH_NO_VARIATION: "过滤后的数据变异不足，无法降维。",
  RESEARCH_NO_MATCHING_GENE_SETS: "GMT 与输入基因 ID 没有足够重叠。请核对物种和 ID 类型。",
  RESEARCH_GMT_INVALID: "GMT 每行至少需要基因集名称、描述和一个基因 ID，名称不可重复。",
  RESEARCH_MEX_INVALID: "请检查 10x 三个文件的维度、基因 ID 和条形码是否对应。",
  RESEARCH_MEX_LIMIT: "10x 输入上限为 12,000 个细胞、65,000 个特征和 1,500 万个非零条目。",
  RESEARCH_TOO_FEW_CELLS: "质控后至少需要保留 30 个细胞。",
  RESEARCH_PACKAGE_MISSING: "本机 R 缺少这个流程所需的软件包。",
  RESEARCH_APPROVAL_CONFLICT: "这份审批已处理或已变化。请重新打开分析面板查看。",
  RESEARCH_INPUT_CHANGED: "输入文件或计算脚本发生变化。请重新上传并生成待审计划。",
  RESEARCH_INTERRUPTED: "服务退出时计算中断。请重新提交分析。",
  R_EXECUTION_TIMEOUT: "R 超过运行时限。请检查输入规模。",
};

export function ResearchPanel({ api, chat }: { api: ApiClient; chat: string }) {
  const [kind, setKind] = useState<ResearchKind>("edger");
  const [runs, setRuns] = useState<ResearchRun[]>([]);
  const [selected, setSelected] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const run = runs.find(item => item.id === selected);
  const active = run?.status === "QUEUED" || run?.status === "RUNNING";
  const bulk = kind === "edger" || kind === "limma-voom";
  const batchOnly = kind === "batch";

  useEffect(() => {
    const controller = new AbortController();
    void api.researchHistory(chat, controller.signal).then(data => {
      if (controller.signal.aborted) return;
      setRuns(data);
      setSelected(data[0]?.id ?? "");
      setLoaded(true);
    }).catch(cause => {
      if (!controller.signal.aborted) {
        setError(accessFailure(cause, "无法读取分析历史。请重新打开分析面板。"));
      }
    });
    return () => controller.abort();
  }, [api, chat]);

  useEffect(() => {
    if (!active || !selected) return;
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const next = await api.researchRun(chat, selected, controller.signal);
        if (controller.signal.aborted) return;
        setRuns(items => items.map(item => item.id === next.id ? next : item));
        if (next.status !== "QUEUED" && next.status !== "RUNNING") return;
      } catch {
        if (controller.signal.aborted) return;
      }
      timer = window.setTimeout(poll, 1200);
    }
    timer = window.setTimeout(poll, 600);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [active, api, chat, selected]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const value = (key: string) => String(form.get(key) ?? "").trim();
    const plan = kind === "scrna" ? {
      kind, min_genes: Number(value("min_genes")), max_mito_pct: Number(value("max_mito_pct")),
      resolution: Number(value("resolution")),
    } : batchOnly ? {
      kind, batch: value("batch"), factor: value("factor") || null,
    } : {
      kind, alpha: Number(value("alpha")),
      ...(bulk ? { factor: value("factor"), numerator: value("numerator"),
        denominator: value("denominator"), batch: value("batch") || null } : {}),
    };
    const upload = new FormData();
    upload.set("plan", JSON.stringify(plan));
    for (const [name, part] of form) {
      if (part instanceof File && part.name) upload.append(name, part);
    }
    setBusy(true);
    setError("");
    try {
      const next = await api.createResearch(chat, upload);
      setRuns(items => [next, ...items]);
      setSelected(next.id);
      setConfirmed(false);
    } catch (cause) {
      setError(accessFailure(cause, cause instanceof ApiError && ERRORS[cause.code] ||
        "无法保存待审分析。请检查文件后重试。"));
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    if (busy || !run || !confirmed || run.status !== "AWAITING_APPROVAL") return;
    setBusy(true);
    setError("");
    try {
      const next = await api.approveResearch(chat, run.id, run.digest);
      setRuns(items => items.map(item => item.id === next.id ? next : item));
      setConfirmed(false);
    } catch (cause) {
      setError(accessFailure(cause, cause instanceof ApiError && ERRORS[cause.code] ||
        "审批提交失败。请检查连接并重新查看运行状态。"));
    } finally {
      setBusy(false);
    }
  }

  return <section className="research-panel" aria-label="分析流程">
    <div className="research-main">
      <h2>分析流程</h2>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="research-card" onSubmit={submit}>
        <label>分析方法
          <select value={kind} onChange={event => setKind(event.currentTarget.value as ResearchKind)}>
            {Object.entries(METHODS).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
          </select>
        </label>
        <div key={kind}>
          {(bulk || batchOnly) && <>
            <p>计数矩阵首列为基因 ID，其余列为样本 ID。样本表需有 sample_id。</p>
            <div className="research-fields">
              <InputFile name="counts" accept=".csv,.tsv,.txt" />
              <InputFile name="metadata" accept=".csv,.tsv,.txt" />
              <label>{batchOnly ? "保留的生物分组列（可选）" : "分组列"}
                <input name="factor" defaultValue={bulk ? "condition" : ""} required={bulk} maxLength={128} />
              </label>
              <label>{batchOnly ? "批次列" : "批次列（可选）"}
                <input name="batch" required={batchOnly} maxLength={128} />
              </label>
              {bulk && <>
                <label>比较组<input name="numerator" required maxLength={128} /></label>
                <label>对照组<input name="denominator" required maxLength={128} /></label>
              </>}
            </div>
            <p>{batchOnly ? "输出校正前后 PCA 和校正后的 log-CPM 矩阵，用于可视化。" :
              "指定批次列后，差异模型会控制批次，并另外输出保留分组效应的校正 PCA。"}</p>
          </>}
          {kind === "pathway" && <>
            <p>差异统计表需包含 feature_id、log2FoldChange 和 padj。按上调和下调分别做 ORA。</p>
            <InputFile name="statistics" accept=".csv,.tsv,.txt" />
          </>}
          {kind === "scrna" ? <>
            <p>上传同一份 10x 矩阵的三个文件。输出质控、PCA、聚类、UMAP 和标记基因。</p>
            <div className="research-fields">
              <InputFile name="matrix" accept=".mtx,.gz" />
              <InputFile name="features" accept=".tsv,.gz" />
              <InputFile name="barcodes" accept=".tsv,.gz" />
              <label>每细胞最少基因数<input type="number" name="min_genes" min={10} max={10000} defaultValue={200} required /></label>
              <label>线粒体比例上限（%）<input type="number" name="max_mito_pct" min={0.1} step="any" max={100} defaultValue={20} required /></label>
              <label>聚类分辨率<input type="number" name="resolution" min={0.01} step="any" max={2} defaultValue={0.6} required /></label>
            </div>
          </> : !batchOnly && <label>FDR 阈值<input type="number" name="alpha" min={0.000001} max={0.999999} step="any" defaultValue={0.05} required /></label>}
          {!batchOnly && <InputFile name="gene_sets" accept=".gmt,.txt" optional={kind !== "pathway"}
            label={kind === "scrna" ? "聚类标记签名 GMT" : "通路基因集 GMT"} />}
          <p>{kind === "scrna" ? "签名匹配使用基因 ID 或符号，输出待核对的聚类标签。" :
            !batchOnly && "GMT 的基因 ID 需与输入表一致。"} 输入总大小上限 32 MiB。</p>
        </div>
        <button type="submit" disabled={busy || !loaded}>生成待审计划</button>
      </form>
      {runs.length > 0 && <label>运行历史
        <select value={selected} disabled={busy} onChange={event => {
          setSelected(event.currentTarget.value); setConfirmed(false); setError("");
        }}>
          {runs.map(item => <option key={item.id} value={item.id}>
            {METHODS[item.plan.kind]} · {new Date(item.created_at).toLocaleString()} · {STATUS[item.status]}
          </option>)}
        </select>
      </label>}
      {run && <section className="research-card" aria-label="运行结果">
        <h3>{METHODS[run.plan.kind]}</h3>
        <p role="status">{STATUS[run.status]}</p>
        <dl className="research-values">
          {Object.entries(run.plan).filter(([key, value]) => key !== "kind" && value !== null)
            .map(([key, value]) => <div key={key}><dt>{LABELS[key] ?? key}</dt><dd>{String(value)}</dd></div>)}
        </dl>
        {run.status === "AWAITING_APPROVAL" && <>
          <p>输入文件已保存。请核对所选方法、输入和参数。</p>
          <ul className="research-links">{Object.entries(run.input_hashes).map(([key, hash]) =>
            <li key={key} title={hash}>{LABELS[key]} · <code>{hash.slice(0, 12)}</code></li>)}</ul>
          <label className="research-confirm"><input type="checkbox" checked={confirmed}
            onChange={event => setConfirmed(event.currentTarget.checked)} />我已核对输入和参数</label>
          <button type="button" onClick={() => void approve()} disabled={!confirmed || busy}>批准并运行</button>
        </>}
        {run.error && <p role="alert" className="error">{ERRORS[run.error] ?? "分析执行失败。"} <code>{run.error}</code></p>}
        {run.status === "COMPLETED" && <>
          {run.summary && <dl className="research-values">
            {Object.entries({ ...run.summary, ...enrichmentSummary(run.summary.enrichment) }).filter(([key, value]) => LABELS[key] && typeof value === "number")
              .map(([key, value]) => <div key={key}><dt>{LABELS[key]}</dt><dd>{String(value)}</dd></div>)}
          </dl>}
          <ul className="research-links">{run.artifacts.map(({ name }) => {
            const url = api.researchArtifactUrl(chat, run.id, name);
            return <li key={name}>{name === "report.html"
              ? <a href={url} target="_blank" rel="noopener">打开分析报告</a>
              : <a href={url} download={name}>{name}</a>}</li>;
          })}</ul>
          <div className="research-plots">{run.artifacts.filter(({ name }) => name.endsWith(".png"))
            .map(({ name }) => <figure key={name}>
              <img loading="lazy" src={api.researchArtifactUrl(chat, run.id, name)} alt={name} />
              <figcaption>{name}</figcaption>
            </figure>)}</div>
        </>}
      </section>}
    </div>
  </section>;
}

function enrichmentSummary(value: object | string | number | boolean | null) {
  return value && typeof value === "object" ? value : {};
}

function InputFile({ name, accept, optional = false, label = LABELS[name] }: {
  name: string; accept: string; optional?: boolean; label?: string;
}) {
  return <label>{label}{optional && "（可选）"}
    <input type="file" name={name} accept={accept} required={!optional} />
  </label>;
}
