import { useEffect, useMemo, useState } from 'react';
import { appLinks } from '../../apps/links';
import './dry-lab-home.css';

type EntityFilter = 'all' | 'omics' | 'aidd' | 'structure' | 'eval';

interface DryLabTool {
  id: string;
  name: string;
  entity: Exclude<EntityFilter, 'all'>;
  entityLabel: string;
  engine: string;
  contract: string;
  prompt: string;
  href?: string;
  hrefLabel?: string;
}

const TEMPLATES = [
  {
    id: 'rag',
    badge: '01 · 文献检索',
    tag: '混合 RAG',
    tone: 'teal',
    title: '私有文献证据问答',
    summary: '基于 E5 向量 + Qdrant 混合检索，输出原文段落定位与可审计引用，拒绝臆测。',
    prompt: '请检索私有文献知识库中关于目标靶点（如 ABL1 DFG-out 构象与耐药突变）的证据，并附原文段落引用。',
  },
  {
    id: 'geo',
    badge: '02 · 数据探索',
    tag: 'GEO + QC',
    tone: 'sky',
    title: 'GEO 元数据对齐与质控',
    summary: '自动清洗 HTSeq/STAR 脏行、核对样本分组方向，确定性拦截分组反转。',
    prompt: '请搜索并检查 GEO 肺腺癌配对样本数据集（如 GSE81089），先核对样本元数据分布再生成 edgeR 配对方案。',
  },
  {
    id: 'smiles',
    badge: '03 · 干实验工具',
    tag: 'MCP 审批',
    tone: 'amber',
    title: '单分子 SMILES 即时审计',
    summary: '内存级校验结构泄漏、PAINS、Tanimoto 适用域、跨架构分歧与 ADMET 风险。',
    prompt: '请调用 aidd_audit_smiles 审计以下候选分子（predicted_pic50=8.42, arch_disagreement=0.733）：O=C1C=CC(=O)C=C1CCc1ccccc1',
  },
  {
    id: 'closed-loop',
    badge: '04 · 端到端工作流',
    tag: '3 层闭环',
    tone: 'emerald',
    title: 'ABL1 药物重定位闭环',
    summary: '串联模型划分偏移归因 → 候选库 AD/ADMET 门控 → 3.2 ns MD/MM-GBSA 物理复核。',
    prompt: '请执行 ABL1 3 层 AIDD 闭环审计：先调用 aidd_eval_splits 诊断 Source Split 架构反转，再调用 aidd_molecule_audit 过滤候选库，最后调用 aidd_audit_md_mmpbsa 审计 3.2 ns MD 稳定性。',
  },
] as const;

const DRY_LAB_TOOLS: DryLabTool[] = [
  {
    id: 'bulk-rnaseq',
    name: 'Bulk RNA-seq 差异与通路富集',
    entity: 'omics',
    entityLabel: '多组学',
    engine: '确定性 R + Python',
    contract: 'Counts + Metadata → DESeq2/edgeR/limma + Hallmark/KEGG ORA + PCA 诊断',
    prompt: '请对当前项目中的 Bulk RNA-seq 计数矩阵执行样本质控、差异表达分析（DESeq2/edgeR）与通路富集（ORA）。',
  },
  {
    id: 'scrna',
    name: '单细胞 Seurat 聚类与自动注释',
    entity: 'omics',
    entityLabel: '多组学',
    engine: '确定性 R + Marker 库',
    contract: '10x MEX → UMAP + 10 类常见免疫/组织亚群自动注释 + Marker 表',
    prompt: '请导入 10x PBMC 单细胞参考集并运行聚类与内置标准 Marker 自动细胞类型注释。',
  },
  {
    id: 'spatial',
    name: '空间转录组 Visium 空间域分析',
    entity: 'omics',
    entityLabel: '多组学',
    engine: '确定性 R',
    contract: 'Visium 矩阵 → 空间域聚类 + 空间高变基因图谱',
    prompt: '请对空间转录组 Visium 数据执行空间域聚类并生成可视化报告。',
  },
  {
    id: 'proteomics',
    name: '蛋白质组 limma LFQ 差异分析',
    entity: 'omics',
    entityLabel: '多组学',
    engine: '确定性 R',
    contract: 'LFQ 丰度表 → 缺失率质控 + limma 差异检验',
    prompt: '请检查蛋白质组 LFQ 丰度矩阵缺失率并执行 limma 差异分析。',
  },
  {
    id: 'genomics',
    name: '基因组 VCF 变异质控',
    entity: 'omics',
    entityLabel: '多组学',
    engine: '确定性 Python/R',
    contract: 'VCF → 变异质量分布 + 过滤统计摘要',
    prompt: '请对当前基因组 VCF 文件执行变异质控并输出摘要报告。',
  },
  {
    id: 'aidd-batch',
    name: 'AIDD 候选库 QC / AD / ADMET 审计',
    entity: 'aidd',
    entityLabel: '小分子 AIDD',
    engine: 'MCP 人工审批',
    contract: 'SMILES CSV → 6 阶段漏斗 + 去重防泄漏 + PAINS/AD/分歧度/ADMET',
    prompt: '请调用 aidd_molecule_audit 审计当前 ABL1 候选分子库，汇总 6 阶段漏斗与被拦截的高风险陷阱。',
    href: `${appLinks.control}#aidd`,
    hrefLabel: '打开审计台',
  },
  {
    id: 'aidd-smiles',
    name: '单分子 SMILES 即时风险校验',
    entity: 'aidd',
    entityLabel: '小分子 AIDD',
    engine: 'MCP 人工审批',
    contract: '单条 SMILES → 结构泄漏 / PAINS / Tanimoto AD / 跨架构分歧判决',
    prompt: '请调用 aidd_audit_smiles 审计这条 SMILES：Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1',
  },
  {
    id: 'aidd-md',
    name: 'MD 稳定性与 MM-GBSA 物理审计',
    entity: 'structure',
    entityLabel: '复合物与 MD',
    engine: 'MCP 人工审批',
    contract: 'MD/MM-GBSA CSV → 构象漂移 + 极性去溶剂化 + 电荷/短时 MD 边界',
    prompt: '请调用 aidd_audit_md_mmpbsa 审计 ABL1 3.2 ns Amber 18 MD 与 MM-GBSA 能量分解结果并核对物理证据边界。',
    href: `${appLinks.control}#aidd`,
    hrefLabel: '打开对比台',
  },
  {
    id: 'aidd-splits',
    name: 'AIDD 模型划分评测与偏移归因',
    entity: 'eval',
    entityLabel: '评测与 RAG',
    engine: 'MCP 人工审批',
    contract: 'OOF CSV → Random/Scaffold/Source 对比 + 架构反转 + Source 归因',
    prompt: '请调用 aidd_eval_splits 对比 Random / Scaffold / Source 划分指标并输出高误差 Source 组偏差归因。',
    href: `${appLinks.control}#aidd`,
    hrefLabel: '查看基准',
  },
  {
    id: 'rag-hub',
    name: '私有文献知识库混合 RAG',
    entity: 'eval',
    entityLabel: '评测与 RAG',
    engine: 'E5 + Qdrant 混合检索',
    contract: 'PDF / Markdown 文献 → 原文证据定位 + 可审计问答',
    prompt: '请检索私有文献知识库并列出与当前课题直接相关的实验协议与引用段落。',
    href: appLinks.knowledge,
    hrefLabel: '进入知识库',
  },
];

const ENTITY_PILLS: Array<{ id: EntityFilter; label: string }> = [
  { id: 'all', label: '全部 (10)' },
  { id: 'omics', label: '多组学 Omics (5)' },
  { id: 'aidd', label: '小分子 AIDD (2)' },
  { id: 'structure', label: '复合物与 MD (1)' },
  { id: 'eval', label: '模型评测与 RAG (2)' },
];

export function DryLabHome({
  domainMode = 'all',
  mcpCount,
  skillCount,
  onLaunchPrompt,
  onOpenSettings,
}: {
  domainMode?: 'all' | 'omics' | 'aidd';
  mcpCount: number;
  skillCount: number;
  onLaunchPrompt: (prompt: string, title?: string) => void;
  onOpenSettings: () => void;
}) {
  const [entity, setEntity] = useState<EntityFilter>(domainMode === 'omics' ? 'omics' : domainMode === 'aidd' ? 'aidd' : 'all');
  const [query, setQuery] = useState('');

  useEffect(() => {
    setEntity(domainMode === 'omics' ? 'omics' : domainMode === 'aidd' ? 'aidd' : 'all');
  }, [domainMode]);

  const filteredTools = useMemo(() => {
    const q = query.trim().toLowerCase();
    return DRY_LAB_TOOLS.filter((tool) => {
      const matchEntity = entity === 'all' || tool.entity === entity;
      const matchQuery =
        !q ||
        tool.name.toLowerCase().includes(q) ||
        tool.contract.toLowerCase().includes(q) ||
        tool.engine.toLowerCase().includes(q);
      return matchEntity && matchQuery;
    });
  }, [entity, query]);

  return (
    <div className="drylab-home">
      <div className="drylab-container">
        <section className="drylab-hero">
          <div className="drylab-hero-copy">
            <span className="drylab-eyebrow">BIO-AGENT · SCIENTIFIC DRY-LAB WORKBENCH</span>
            <h1>今天想推进哪项科研假设？</h1>
            <p>
              统一融合五类多组学确定性统计、3 层 AIDD 药物发现闭环与私有文献混合 RAG。所有统计与化学计算均由确定性引擎执行，关键工具受人工审批门控。
            </p>
          </div>
          <div className="drylab-status-strip">
            <span className="drylab-stat-pill is-live">HITL 审批门控开启</span>
            <span className="drylab-stat-pill">MCP 服务：{mcpCount}</span>
            <span className="drylab-stat-pill">已加载 Skills：{skillCount}</span>
            <button type="button" className="drylab-stat-link" onClick={onOpenSettings}>
              配置模型 / MCP →
            </button>
          </div>
        </section>

        <section className="drylab-section" aria-label="一键科研模板">
          <div className="drylab-section-head">
            <div>
              <h2>4 类一键科研模板</h2>
              <p>点击任意模板卡片，自动打开对话并预填可执行的工具指令。</p>
            </div>
          </div>
          <div className="drylab-template-grid">
            {TEMPLATES.map((tpl) => (
              <button
                key={tpl.id}
                type="button"
                className={`drylab-template-card tone-${tpl.tone}`}
                onClick={() => onLaunchPrompt(tpl.prompt, tpl.title)}
              >
                <div className="drylab-card-meta">
                  <span className="drylab-card-badge">{tpl.badge}</span>
                  <span className="drylab-card-tag">{tpl.tag}</span>
                </div>
                <strong>{tpl.title}</strong>
                <p>{tpl.summary}</p>
              </button>
            ))}
          </div>
        </section>

        <section className="drylab-section" aria-label="干实验工具目录">
          <div className="drylab-section-head">
            <div>
              <h2>干实验工具目录</h2>
              <p>全部算子均已落地，每张卡片显式标注执行引擎与输入/输出契约。</p>
            </div>
            <input
              type="search"
              className="drylab-search"
              placeholder="搜索干实验工具（DESeq2 / PAINS / MM-GBSA）…"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>

          <div className="drylab-filter-row" role="group" aria-label="按生物实体筛选">
            {ENTITY_PILLS.map((pill) => (
              <button
                key={pill.id}
                type="button"
                className="drylab-filter-pill"
                aria-pressed={entity === pill.id}
                onClick={() => setEntity(pill.id)}
              >
                {pill.label}
              </button>
            ))}
          </div>

          <div className="drylab-tool-grid">
            {filteredTools.map((tool) => (
              <article key={tool.id} className="drylab-tool-card">
                <div className="drylab-tool-top">
                  <span className="drylab-engine-pill">{tool.engine}</span>
                  <span className="drylab-entity-label">{tool.entityLabel}</span>
                </div>
                <h3>{tool.name}</h3>
                <p className="drylab-contract">{tool.contract}</p>
                <div className="drylab-tool-actions">
                  <button
                    type="button"
                    className="drylab-btn-fill"
                    onClick={() => onLaunchPrompt(tool.prompt, tool.name)}
                  >
                    填入对话
                  </button>
                  {tool.href && (
                    <a className="drylab-btn-link" href={tool.href}>
                      {tool.hrefLabel ?? '打开面板'}
                    </a>
                  )}
                </div>
              </article>
            ))}
            {filteredTools.length === 0 && (
              <p className="drylab-empty-filter">未找到匹配的干实验工具，请尝试其他关键词。</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
