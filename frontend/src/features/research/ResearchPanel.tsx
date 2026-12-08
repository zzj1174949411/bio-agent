import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiClient, ApiError } from "../../api/client";
import { accessFailure } from "../../api/ownerSession";
import type { PublicSearch, ResearchKind, ResearchPlan, ResearchRun, ResearchStatus } from "../../api/research";
import { PaperReproduction } from "./PaperReproduction";
import "./research.css";

const METHODS: Record<ResearchKind, string> = {
  edger: "Bulk RNA-seq · edgeR",
  "limma-voom": "Bulk RNA-seq · limma-voom",
  batch: "独立批次校正 · limma",
  pathway: "独立通路富集 · ORA",
  scrna: "单细胞 RNA-seq · Seurat",
  spatial: "空间转录组 · 10x Visium",
  proteomics: "定量蛋白质组 · limma",
  genome: "基因组变异 · VCF 质控",
  paper: "论文逐图复现",
};
const METHOD_GROUPS: Record<string, ResearchKind[]> = {
  "批量转录组": ["edger", "limma-voom", "batch", "pathway"],
  "单细胞与空间": ["scrna", "spatial"],
  "蛋白质组": ["proteomics"],
  "基因组": ["genome"],
  "论文复现": ["paper"],
};
const STATUS: Record<ResearchStatus, string> = {
  AWAITING_APPROVAL: "待审批",
  QUEUED: "排队中",
  RUNNING: "R 正在计算",
  COMPLETED: "计算完成",
  FAILED: "计算失败",
  INTERRUPTED: "运行中断",
  CANCELLED: "已暂停",
};
const LABELS: Record<string, string> = {
  factor: "分组列", numerator: "比较组", denominator: "对照组", batch: "批次列",
  alpha: "FDR 阈值", seed: "随机种子", min_genes: "最少检出基因数",
  max_mito_pct: "线粒体比例上限（%）", resolution: "聚类分辨率",
  counts: "基因计数矩阵", metadata: "样本信息表", gene_sets: "GMT 基因集", statistics: "差异统计表",
  matrix: "matrix.mtx", features: "features.tsv", barcodes: "barcodes.tsv",
  positions: "组织坐标 CSV", abundance: "蛋白丰度表", vcf: "变异文件 VCF",
  gene: "表达图基因", normalization: "标准化", pass_only: "仅保留 PASS",
  input_spots: "输入 spot", in_tissue_spots: "组织内 spot", retained_spots: "保留 spot",
  domains: "表达域数", morans_i: "Moran’s I",
  input_proteins: "输入蛋白", tested_proteins: "受检蛋白", excluded_proteins: "排除蛋白",
  significant: "显著结果", input_records: "输入位点", retained_records: "保留位点",
  gt_records: "含 GT 的保留位点", ti_tv: "Ti/Tv",
  paper_id: "论文版本标识", paper_targets: "登记目标", matched_targets: "核对吻合",
  paper_annotations: "历史基因注释", paper_reference: "原始对照数据",
  paper_gene_sets: "小鼠 MSigDB C2 v5.1",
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
  RESEARCH_TOO_FEW_SPOTS: "质控后至少需要保留 30 个组织内 spot。",
  RESEARCH_POSITIONS_INVALID: "每个矩阵条形码必须唯一匹配坐标表中的一个 spot。",
  RESEARCH_SPATIAL_GENE_INVALID: "请输入该矩阵中唯一的基因 ID 或基因符号。",
  RESEARCH_TOO_FEW_PROTEINS: "至少需要 3 个在每份样本中均有正值丰度的蛋白。",
  RESEARCH_VCF_INVALID: "请检查 VCF 表头、位点字段或 GT 等位基因。",
  RESEARCH_VCF_LIMIT: "VCF 超过解压、位点或样本规模上限，请先提取需要的范围。",
  RESEARCH_PUBLIC_QUERY_INVALID: "请输入至少两个字符，或留空查看已核对示例。",
  RESEARCH_PUBLIC_UNAVAILABLE: "暂时无法下载公开文件。可重试或上传本地文件。",
  RESEARCH_PUBLIC_CHECKSUM: "公开文件与登记的校验值不一致。请检查来源或上传其他文件。",
  RESEARCH_PUBLIC_NOT_IMPORTABLE: "此数据未接入直接导入。请按说明准备后上传。",
  RESEARCH_PUBLIC_FILTER_INCOMPATIBLE: "示例未应用过滤，请取消仅保留 PASS 后导入。",
  RESEARCH_PAPER_UNKNOWN: "未登记该版论文。",
  RESEARCH_PAPER_SOURCE_UNAVAILABLE: "论文原始资料暂不可达，请重试准备。",
  RESEARCH_PAPER_SOURCE_CHECKSUM: "论文来源文件与登记哈希不一致。",
  RESEARCH_PAPER_SOURCE_LIMIT: "论文来源文件超出登记的下载边界。",
  RESEARCH_PAPER_INPUT_INVALID: "论文输入与已登记的样本或数据格式不符。",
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
  const [passOnly, setPassOnly] = useState(false);
  const run = runs.find(item => item.id === selected);
  const active = run?.status === "QUEUED" || run?.status === "RUNNING";
  const bulk = kind === "edger" || kind === "limma-voom";
  const batchOnly = kind === "batch";
  const spatial = kind === "spatial";
  const proteomics = kind === "proteomics";
  const usesFdr = bulk || proteomics || kind === "pathway";
  const usesGmt = bulk || kind === "pathway" || kind === "scrna";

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
    const plan: ResearchPlan = { kind };
    if (usesFdr) plan.alpha = Number(value("alpha"));
    if (bulk || proteomics) {
      plan.factor = value("factor");
      plan.numerator = value("numerator");
      plan.denominator = value("denominator");
    }
    if (batchOnly || bulk) plan.batch = value("batch") || null;
    if (batchOnly) plan.factor = value("factor") || null;
    if (kind === "scrna" || spatial) {
      plan.min_genes = Number(value("min_genes"));
      plan.resolution = Number(value("resolution"));
    }
    if (kind === "scrna") plan.max_mito_pct = Number(value("max_mito_pct"));
    if (spatial) plan.gene = value("gene") || null;
    if (proteomics) plan.normalization = value("normalization");
    if (kind === "genome") plan.pass_only = passOnly;
    const upload = new FormData();
    upload.set("plan", JSON.stringify(plan));
    for (const [name, part] of form) {
      if (part instanceof File && part.name) upload.append(name, part);
    }
    await create(() => api.createResearch(chat, upload));
  }

  async function create(request: () => Promise<ResearchRun>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const next = await request();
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
      <details className="research-create" open={runs.length === 0}>
        <summary>新建分析</summary>
        <div className="research-create-fields">
          <label>分析方法
            <select value={kind} disabled={busy} onChange={event => setKind(event.currentTarget.value as ResearchKind)}>
              {Object.entries(METHOD_GROUPS).map(([label, methods]) => <optgroup key={label} label={label}>
                {methods.map(method => <option key={method} value={method}>{METHODS[method]}</option>)}
              </optgroup>)}
            </select>
          </label>
          {kind === "paper" && <PaperReproduction key={chat} api={api} chat={chat} busy={busy || !loaded}
            onPrepare={paper => create(() => api.prepareResearchPaper(chat, paper))} />}
          {kind !== "pathway" && kind !== "paper" && <PublicDatasets key={`${chat}:${kind}`} api={api} chat={chat} kind={kind}
            busy={busy || !loaded} passOnly={passOnly} onImport={source => create(() =>
              api.importPublicResearch(chat, source, { kind, pass_only: passOnly }))} />}
          {kind !== "paper" && <form className="research-card" onSubmit={submit}>
            <h3>上传输入文件</h3>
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
              {(kind === "scrna" || spatial) && <>
                <p>{spatial ? "上传单张 Visium 切片的 MEX 和对应的组织坐标。输出 spot 质控、PCA 和探索性表达域。" :
                  "上传同一份 10x 矩阵的三个文件。输出质控、PCA、聚类、UMAP 和标记基因。"}</p>
                <div className="research-fields">
                  <InputFile name="matrix" accept=".mtx,.gz" />
                  <InputFile name="features" accept=".tsv,.gz" />
                  <InputFile name="barcodes" accept=".tsv,.gz" />
                  {spatial && <InputFile name="positions" accept=".csv" />}
                  <label>{spatial ? "每 spot 最少基因数" : "每细胞最少基因数"}
                    <input type="number" name="min_genes" min={10} max={10000} defaultValue={spatial ? 100 : 200} required />
                  </label>
                  {!spatial && <label>线粒体比例上限（%）<input type="number" name="max_mito_pct" min={0.1}
                    step="any" max={100} defaultValue={20} required /></label>}
                  <label>聚类分辨率<input type="number" name="resolution" min={0.01} step="any" max={2} defaultValue={0.6} required /></label>
                  {spatial && <label>表达图基因（可选）<input name="gene" maxLength={128} /></label>}
                </div>
              </>}
              {proteomics && <>
                <p>丰度表首列为 protein_id，其余列为线性强度，列名需与样本表 sample_id 对应。
                  零值和空值计入缺失率。统计和 PCA 使用在全部样本中有正值的蛋白。</p>
                <div className="research-fields">
                  <InputFile name="abundance" accept=".csv,.tsv,.txt" />
                  <InputFile name="metadata" accept=".csv,.tsv,.txt" />
                  <label>分组列<input name="factor" defaultValue="condition" required maxLength={128} /></label>
                  <label>比较组<input name="numerator" required maxLength={128} /></label>
                  <label>对照组<input name="denominator" required maxLength={128} /></label>
                  <label>标准化<select name="normalization">
                    <option value="median">Log2 后对齐样本中位数</option>
                    <option value="none">仅 Log2 转换</option>
                  </select></label>
                </div>
              </>}
              {kind === "genome" && <>
                <p>接受已有的 VCF 或 VCF.gz。输出位点分类、染色体、FILTER、Ti/Tv 和可用的样本 GT 质控。</p>
                <InputFile name="vcf" accept=".vcf,.gz,.bgz" />
                <label className="research-confirm"><input type="checkbox" checked={passOnly}
                  onChange={event => setPassOnly(event.currentTarget.checked)} />仅保留 PASS 位点</label>
              </>}
              {usesFdr && <label>FDR 阈值<input type="number" name="alpha" min={0.000001}
                max={0.999999} step="any" defaultValue={0.05} required /></label>}
              {usesGmt && <InputFile name="gene_sets" accept=".gmt,.txt" optional={kind !== "pathway"}
                label={kind === "scrna" ? "聚类标记签名 GMT" : "通路基因集 GMT"} />}
              <p>{kind === "scrna" ? "签名匹配使用基因 ID 或符号，输出待核对的聚类标签。" :
                usesGmt && "GMT 的基因 ID 需与输入表一致。"} 输入总大小上限 32 MiB。</p>
            </div>
            <button type="submit" disabled={busy || !loaded}>生成待审计划</button>
          </form>}
        </div>
      </details>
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
        {run.source && <p>公开来源 <a href={run.source.catalog_url} target="_blank" rel="noreferrer">
          {run.source.accession}</a>。下载哈希及处理方式可在 manifest.json 中核对。</p>}
        <dl className="research-values">
          {Object.entries(run.plan).filter(([key, value]) => key !== "kind" && value !== null)
            .map(([key, value]) => <div key={key}><dt>{LABELS[key] ?? key}</dt>
              <dd>{typeof value === "boolean" ? (value ? "是" : "否") : String(value)}</dd></div>)}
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
          {run.plan.kind === "paper" && <p>
            {run.summary?.paper_judgment === "matched" ? "登记目标均在对照标准内。" :
              "部分登记目标有差异，请查阅逐图报告。"}
          </p>}
          {run.summary && <dl className="research-values">
            {Object.entries({ ...run.summary, ...enrichmentSummary(run.summary.enrichment) }).filter(([key, value]) => LABELS[key] && typeof value === "number")
              .map(([key, value]) => <div key={key}><dt>{LABELS[key]}</dt><dd>{String(value)}</dd></div>)}
          </dl>}
          <ul className="research-links">{run.artifacts.map(({ name }) => {
            const url = api.researchArtifactUrl(chat, run.id, name);
            if (name === "report.html") {
              return <li key={name}><a href={url} target="_blank" rel="noopener">打开分析报告</a></li>;
            }
            const interactive = name === "interactive-md.html" || name === "interactive-mds.html";
            return <li key={name}>{interactive && <>
              <a href={url} target="_blank" rel="noopener">
                {name === "interactive-md.html" ? "打开交互 MD 图" : "打开交互 MDS 图"}
              </a>{" · "}</>}
            <a href={url} download={name}>{name}</a></li>;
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

function PublicDatasets({ api, chat, kind, busy, passOnly, onImport }: {
  api: ApiClient; chat: string; kind: ResearchKind; busy: boolean; passOnly: boolean;
  onImport: (source: string) => Promise<void>;
}) {
  const [request, setRequest] = useState<{ query: string }>();
  const [result, setResult] = useState<PublicSearch>();
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!request) return;
    const controller = new AbortController();
    void api.searchPublicResearch(chat, kind, request.query, controller.signal).then(data => {
      if (!controller.signal.aborted) setResult(data);
    }).catch(cause => {
      if (!controller.signal.aborted) setError(accessFailure(cause,
        cause instanceof ApiError && ERRORS[cause.code] || "公开目录暂时不可用。仍可上传文件。"));
    }).finally(() => {
      if (!controller.signal.aborted) setSearching(false);
    });
    return () => controller.abort();
  }, [api, chat, kind, request]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = String(new FormData(event.currentTarget).get("query") ?? "").trim();
    setSearching(true);
    setResult(undefined);
    setError("");
    setRequest({ query });
  }

  return <section className="research-card" aria-label="公开数据">
    <h3>公开数据</h3>
    <form onSubmit={search} className="research-search">
      <label>关键词或 accession<input name="query" maxLength={200} placeholder="留空查看可用示例" /></label>
      <button type="submit" disabled={searching || busy}>查找公开数据</button>
    </form>
    {searching && <p role="status">正在查找公开数据</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {result?.unavailable.length ? <p role="status">
      {result.unavailable.join("、")} 暂时无法访问。可使用现有结果或上传文件。
    </p> : null}
    {result?.items.length === 0 && <p>没有匹配的公开数据。可换关键词、留空查看示例，或上传文件。</p>}
    {!!result?.items.length && <ul className="research-sources">
      {result.items.map(item => <li key={item.source_id}>
        <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a>
        <p>{item.provider} · {item.accession} · {item.files}</p>
        <p>{item.preparation}</p>
        {item.importable && (passOnly && kind === "genome"
          ? <p>取消「仅保留 PASS 位点」后可导入此示例。</p>
          : <button type="button" disabled={busy} onClick={() => void onImport(item.source_id)}>
            导入并生成待审计划
          </button>)}
      </li>)}
    </ul>}
  </section>;
}

function InputFile({ name, accept, optional = false, label = LABELS[name] }: {
  name: string; accept: string; optional?: boolean; label?: string;
}) {
  return <label>{label}{optional && "（可选）"}
    <input type="file" name={name} accept={accept} required={!optional} />
  </label>;
}
