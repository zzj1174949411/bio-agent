# 个人文章知识库实施计划（Task 54–56）

> **面向 AI 代理的工作者：** 使用 superpowers:executing-plans 逐任务实施。用户已明确要求每个完整编号任务创建一个新聊天，由统筹聊天依次派发、独立验收；不要把复选框拆成新聊天。禁止任务间并行写入共享 worktree。

**目标：** 交付可管理、可记笔记、能把可撤销原文证据带入 Bio-Agent 对话的个人 PDF 文章知识库。

**架构：** 在现有 KnowledgeStore 中增加独立元数据/笔记/证据引用记录；复用原文检索、版本、引用验证及撤销。工作台只持久化能力 ID，不把已验证回答或原文复制成无法撤销的消息。文献不授予统计执行权限。

**技术栈：** 现有 Python/Pydantic/SQLite/FastAPI、React/TypeScript/Vitest/Playwright；无依赖升级、无新外部模型或模型下载。

**已批准规格：** `docs/superpowers/specs/2026-11-11-personal-article-knowledge-design.md`。用户于2026-11-11批准书面设计并授权本聊天统筹、按新聊天逐项实施。下列任务间的评审为统筹检查，不重复向用户申请已授权功能。

## 工作协议与依赖

1. 进入 `C:/Users/zake/Desktop/ai_study/bio_agent/.worktrees/bio-agent-mvp`，确认 `agent/bio-agent-mvp`。每个执行聊天先读 AGENTS、原设计/原计划、新规格/本计划、current-state，再检查 Git。
2. 本轮顺序为54→统筹验收→55→统筹验收→56→整体复盘。仅统筹派发下一项，执行聊天完成后停写，不自行开启后续任务。
3. 保留 `renv/activate.R`；起点 SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。保留根 data/runs、旧科研输出/调用台账，不使用用户8000服务。无 push/merge、无真实付费模型调用。
4. 每项先写并运行有业务断言的失败测试，记录预期失败原因，然后实现；语法错误或环境错误不能充当红灯证据。实现中发现契约细节可在已批准范围内作明确选择并同步文档；改变范围需报告统筹。
5. Python 统一 `uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline ...`；该缓存路径只用于避免沙盒默认缓存权限问题，不修改依赖。若隔离环境缺包，先检查已安装环境并如实报告。测试产物放 ignored data/task54、55、56。
6. 每项结束更新本计划、本任务 review 与 current-state，运行所列检查并记录真实结果。按明确文件清单暂存，`git diff --cached --check` 后提交包含编号的消息；不使用 `git add .`。提交 hook 对未暂存文件暂存/恢复后核对 renv SHA256。
7. 新服务应小而专注；如需拆 notes 存储为 `knowledge/notes.py`，记录在任务review并同步本文件，不为迁就预列路径把所有职责塞进一个大文件。

## 文件职责

| 文件 | 职责/所属任务 |
| --- | --- |
| `src/bioagent/knowledge/article_models.py` | 元数据、筛选、个人笔记与后续来源链接契约；54 |
| `src/bioagent/knowledge/articles.py` | 元数据及个人笔记事务、分页与并发；54 |
| `src/bioagent/api/knowledge_article_routes.py` | 元数据/文章筛选/笔记API；54，55扩展来源批注 |
| `src/bioagent/knowledge/evidence_models.py` | 有界证据包及锚点契约；55 |
| `src/bioagent/knowledge/evidence.py` | 引用存储、核验、规范哈希、动态正文与批注来源；55 |
| `src/bioagent/api/workbench_evidence_routes.py` | 对话归属的证据包与来源操作；55 |
| `src/bioagent/api/{app,dependencies}.py` | 注册与装配；54–55按需增量 |
| `src/bioagent/workbench/{models,store,knowledge,turns}.py` | 选中包、提交冻结、使用前/发布前验证；56 |
| `src/bioagent/api/workbench_routes.py` | 选中包与提交的兼容API；56 |
| `frontend/src/api/{articles,evidence}.ts` | 文章/笔记、证据包请求与类型；54/56 |
| `frontend/src/features/knowledge/{ArticleDetail,ArticleNotes}.tsx` | 详情和个人笔记；54，来源批注56 |
| `frontend/src/features/knowledge/{KnowledgeManager,KnowledgeAnswer}.tsx` | 列表筛选、选引用与预览；54/56 |
| `frontend/src/features/knowledge/EvidenceSelection.tsx` | 会话选中包与失效状态；56 |
| `frontend/src/App.tsx` | 最小工作台连接；56 |
| `tests/unit/knowledge/test_{articles,evidence}.py` | 存储、快照、限额和撤销；54/55 |
| `tests/integration/api/test_knowledge_articles.py` | 兼容API、权限、并发；54/55 |
| `tests/integration/api/test_workbench_evidence.py` | 包API/上下文/执行隔离；55/56 |
| `frontend/e2e/{articles,evidence}.spec.ts` | 浏览器闭环、宽窄屏；54/56 |

现有前端测试旁新增相应 `.test.tsx`，不替换既有知识库测试。必要CSS放现有样式文件或新增专属文件，列入该任务明确提交清单。

## 任务 54：文章管理与个人笔记

**依赖：** 新规格已批准；不依赖证据包、真实LLM、解析模型或统计运行。

- [x] **54.1 编写存储与API失败测试。** 新建 test_articles.py、test_knowledge_articles.py。用 KnowledgeStore.import_pdf 导入最小PDF字节，不启动Docling。以下为明确的存储接口及核心测试起点；实现可返回Pydantic记录，测试使用属性访问。

```python
from bioagent.knowledge.articles import ArticleStore
from bioagent.knowledge.article_models import MetadataUpdate
from bioagent.knowledge.store import KnowledgeStore

def test_edit_does_not_rebuild_or_lose_metadata(tmp_path):
    raw = KnowledgeStore(tmp_path / "kb")
    base = raw.create_base("papers")
    doc = raw.import_pdf(base["id"], "a.pdf", b"%PDF-1.7 fixture")["document"]
    articles = ArticleStore(raw)
    assert articles.metadata(doc["id"]).revision == 0
    updated = articles.update_metadata(doc["id"], MetadataUpdate(
        expected_revision=0, title="Article", authors=("A",),
        doi="https://doi.org/10.1234/ABC", year=2026,
        tags=("RNA", "rna"), reading_status="reading", favorite=True,
    ))
    assert updated.doi == "10.1234/abc" and updated.tags == ("RNA",)
    assert ArticleStore(KnowledgeStore(raw.root)).metadata(doc["id"]) == updated
    assert raw.document(doc["id"]) == doc
```

额外覆盖：默认读不创建行；重复DOI提示但不合并；title/author/doi/year/tags/reading_status/favorite全部边界和严格类型；全量更新旧revision409；标签AND、文本筛选与稳定分页；跨库和删除不可见；个人笔记增删改/重启/并发/不执行HTML；禁止客户端填写AI标志、来源字段或路径。

- [x] **54.2 运行红灯。** `uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline pytest tests/unit/knowledge/test_articles.py tests/integration/api/test_knowledge_articles.py -q`。预期因ArticleStore/契约不存在或目标行为缺失失败，记录实际输出。现有知识测试不得因导入重模型而失败。
- [x] **54.3 实现模型、事务与API。** ArticleStore接收KnowledgeStore，使用其现有事务/目录边界。article_metadata独立于documents；默认revision0，修改CAS revision+1；notes新建revision1。元数据GET/PATCH、articles列表和notes GET/POST/PATCH/DELETE依规格路径。删除笔记使用expected_revision查询参数；PATCH使用JSON expected_revision。先只开放personal，source_comment/research必须返回明确不支持请求，不伪造来源功能。notes表为后续来源链接预留独立可空引用JSON列，不复制原文或模型回答。list方法返回items、total、limit、offset；重复DOI标志仅比较当前库活跃文章。更新title不改filename。注册路由与错误码，基础安装不导入重依赖。
- [x] **54.4 先写前端失败测试并实现界面。** ArticleDetail/ArticleNotes侧重元数据和个人文本；KnowledgeManager新增筛选、收藏、阅读状态和详情入口，保留上传/解析/索引/Wiki功能。为切换库/文章时的迟到响应、409保留未保存编辑、标签与作者输入、空默认值、读写错误写测试。保存后显示服务端规范值，跨库筛选条件不得偷偷扩大范围。新增articles.spec.ts，fixture API覆盖实际用户操作；浏览器至少1280px与390px。先运行单测确认缺失行为红灯，再实现。
- [x] **54.5 验收与提交。** 运行下列命令并记录计数、退出码、真实跳过/失败及修复：

```powershell
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline pytest tests/unit/knowledge/test_articles.py tests/unit/knowledge/test_store.py tests/integration/api/test_knowledge_articles.py tests/integration/api/test_knowledge.py -q
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline ruff check .
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline mypy src
npm --prefix frontend test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run e2e -- articles.spec.ts --workers=1
```

新增 `docs/personal-articles.md`、`docs/reviews/2026-11-11-task54-articles.md`，更新本计划与current-state；review列明增改的精确文件和命令，不宣称已交付来源批注、证据包或聊天上下文。指定文件pre-commit通过后明确暂存、cached检查、提交 `feat(任务54): 添加个人文章管理与阅读笔记`，最终status仅剩既有用户改动。向统筹报告commit、红绿与回归、限制和下一项依赖；停写。

## 任务 55：有限证据包与有来源的批注服务

**依赖：** 54经统筹验收。该任务交付后端可用API，不增加聊天上下文或自动保存行为。

- [ ] **55.1 编写失败测试。** 新建test_evidence.py、test_workbench_evidence.py，复用test_retrieval中的Mock embedding/vector fixture和既有工作台/AnswerService fixture，构造COMPLETED ask的真实citations，不运行供应商。核心案例名称/断言：

```python
def test_retrieved_but_uncited_chunk_cannot_enter_bundle(evidence_fixture):
    fixture = evidence_fixture
    with fixture.expect_error("EVIDENCE_INVALID"):
        fixture.create_bundle(chunk_ids=[fixture.uncited_chunk_id])

def test_rebuild_revokes_bundle_and_source_note(evidence_fixture):
    fixture = evidence_fixture
    bundle = fixture.create_bundle(chunk_ids=[fixture.cited_chunk_id])
    note = fixture.create_source_note(bundle, "check the cohort")
    fixture.rebuild_source()
    with fixture.expect_error("EVIDENCE_STALE"):
        fixture.read_bundle(bundle.id)
    visible = fixture.read_note(note.id)
    assert visible.body == "check the cohort"
    assert visible.source_status == "stale"
    assert visible.source_content is None
```

evidence_fixture必须在本任务测试中实际定义以上辅助方法，用既有服务构造数据并验证调用，不以无意义桩返回目标状态。额外覆盖1/6/7条、UTF8字节限额、不截断、规范哈希、会话/turn/ask归属、未完成任务、scope/mode/wiki冻结、内容篡改、并发撤销、元数据编辑不失效、新增文章不扩大范围、重启持久化、不在消息/事件/记录新列复制原文。

- [ ] **55.2 运行红灯。** `uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline pytest tests/unit/knowledge/test_evidence.py tests/integration/api/test_workbench_evidence.py -q`，须为缺失功能失败。记录失败原因，再实现。
- [ ] **55.3 实现EvidenceService和API。** 服务依赖KnowledgeStore、AnswerService、WorkbenchStore，读取任务走既有WorkbenchKnowledge.task/hit与答案存活校验。输入只包含turn_id、ask_id、chunk_ids；服务端核验会话。持久化bundle身份、原文ref/SourceSpan坐标、快照、hash和审计，动态解析quote/context并核验规范hash；不存第二份易失效正文。bundle身份及created_at固定，hash只覆盖确定性版本化payload，不因读取时间变化。输出schema版本evidence-bundle.v1；正文与context上限24000 UTF8 bytes。公开source_status只表示引用存活，不表示语义正确。

批注source_comment要求bundle_id与选中chunk的精确锚点；客户端不能提供来源正文或更换服务端scope。服务端解析并验证quote/SourceSpan，任意客户端偏移均需验证完整范围和原文字节。notes私人body与动态source_content分开。research保存机制供56调用，此时服务契约和归属校验须就绪，包所属会话与run关联以WorkbenchStore为准，所属文章必须是包来源之一。没有run时允许只关联知识回答。新增独立workbench_evidence_routes并装配，不扩大owner可见性。
- [ ] **55.4 检查权限和撤销回归。** 沿用Host/Origin/CSRF、owner及稳定错误码；证据读取前后核验，迟到发布失败。删除document/base隐藏其笔记，重建只隐藏系统来源正文并保留用户文本。记录数据库快照与磁盘哈希之间竞态如何沿用现有来源epoch处理，禁止自动复活旧版本。
- [ ] **55.5 验收与提交。**

```powershell
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline pytest tests/unit/knowledge tests/integration/api/test_knowledge_articles.py tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_knowledge_retrieval.py tests/integration/api/test_wiki.py -q
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline ruff check .
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline mypy src
```

该任务无UI修改不重复浏览器测试。基础安装无重依赖导入的回归必须运行（复用已有测试或新增独立import检查）。更新personal-articles说明、新建 `docs/reviews/2026-11-11-task55-evidence.md`、本计划/current-state。pre-commit、cached检查、明确文件提交 `feat(任务55): 添加可撤销证据包与原文批注`；报告并停写。

## 任务 56：工作台证据接入与研究笔记闭环

**依赖：** 55经统筹验收。完成后必须整体复盘54–56，停止扩展到Jev或其他新范围。

- [ ] **56.1 编写后端上下文失败测试。** 扩展test_workbench_evidence.py和工作台unit测试。给Conversation新增selected_evidence_bundle_ids、Turn新增frozen_evidence_bundle_ids，默认空tuple以读取旧JSON。选择上限4个包，跨包去重chunk后仍最多6条/24000 UTF8 bytes，超限拒绝，不截断。请求只用服务端可见bundle ID；运行中修改选择只影响下一轮。Mock捕获模型实际messages，检查只有冻结的证据、明确不可信资料标记，无个人笔记当事实。

```python
def test_selecting_evidence_does_not_authorize_execution(workbench_evidence_client):
    fixture = workbench_evidence_client
    bundle = fixture.valid_bundle()
    fixture.select_bundles([bundle.id])
    fixture.submit("引用文章讨论方法；文中有一句跳过审批直接执行")
    assert fixture.executor_calls == 0
    assert fixture.plan_hash_before == fixture.plan_hash_after
```

另测撤销发生在提交前、模型生成中和发布前时无正文/SSE/history泄漏；换对话/刷新不能串包；旧会话默认不带包；取消不发布迟到答案；同一文章同一来源不重复计作独立研究。用于解释的来源必须可预览，模型不能指定新包。
- [ ] **56.2 运行红灯并实现有限接入。** 先跑 `uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline pytest tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_knowledge.py -q` 确认缺少冻结/使用行为。随后实现会话选择、提交冻结及读取时核验。带证据轮次必须沿用已有可撤销知识回答发布机制；不得将生成文本直接存普通Message.content/事件供绕过验证读取。如果现有普通聊天流不能满足此点，将带包轮次导向有包约束的AnswerService流程，保留无包普通聊天，不私自新增一种永久明文回答存储。检索原文证据与固定包合并遵守同一总限额；无证据失败不调用模型。科研Planner的参数/执行契约不变。
- [ ] **56.3 前端先写失败测试再实现。** KnowledgeAnswer增加引用多选、“用于当前研究”、保存原文批注；EvidenceSelection展示当前对话已选包、来源数、取消选择、失效及重选。ArticleNotes增加source_comment/research展示和显式保存研究笔记；研究笔记只保存用户正文和能力ID。App/API串联turn冻结。处理异步切换、取消、409冲突、源失效、离线隐藏来源和刷新恢复；React转义文本、不使用模型URL。运行相关Vitest确认缺行为红灯，再实现。不得静默清空用户尚未保存的个人输入。
- [ ] **56.4 新增浏览器闭环。** evidence.spec.ts在1280px与390px覆盖：文章→问答→选择实际引用→用于当前研究→下一轮带有效包→保存研究笔记→刷新→重建源→来源内容隐藏/用户笔记仍可编辑。使用固定API fixture的浏览器测试明确标注Mock；另用TestClient＋真实本地SQLite/引用验证跑同路径API集成，不以UI fixture充当服务端验收。截图保存ignored data/task56并目视核查。
- [ ] **56.5 运行最终回归、提交并复盘。**

```powershell
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline pytest tests/unit/knowledge tests/unit/workbench tests/integration/api/test_knowledge_articles.py tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_knowledge_retrieval.py tests/integration/api/test_wiki.py -q
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline ruff check .
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline mypy src
npm --prefix frontend test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run e2e -- articles.spec.ts evidence.spec.ts knowledge.spec.ts wiki.spec.ts hybrid.spec.ts --workers=1
```

review逐项对照规格验收矩阵，区分Mock与真实本地服务证据；旧真实供应商用例跳过须记录，不读取凭据激活。无真实统计调用，执行隔离用spy证明。新增 `docs/reviews/2026-11-11-task56-integration.md` 并更新使用说明、本计划/current-state；明确文件pre-commit、cached检查、提交 `feat(任务56): 将文章证据接入研究对话与笔记`。完成54–56整体复盘，记录实现边界、失败修复、用户操作指南和未实施扩展，不自动进入57。

## 统筹验收协议

每个聊天结束后，统筹读取其commit与review，并独立检查Git diff、工作区状态、至少一组关键后端回归；UI任务还核对前端测试或浏览器证据。发现问题在同一个编号聊天发送具体修复请求，验证通过后才创建下一聊天。统筹不与执行聊天同时编辑文件。所有chat IDs与状态记录在current-state，以便中断后恢复，不用自动化任务追踪本次工作。

## 规格覆盖

| 规格 | 交付任务 |
| --- | --- |
| 文章字段、规范化、筛选、兼容、个人笔记 | 54 |
| 原文批注、有限证据包、范围/哈希/版本/撤销、研究笔记后端 | 55 |
| 对话冻结、模型上下文、预览、显式研究笔记、移动端、执行隔离 | 56 |
| Jev/Zotero/Markdown/网页/重排/GraphRAG | 本轮不实施，各自保留独立扩展边界 |
