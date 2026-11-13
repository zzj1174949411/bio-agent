# 科研管理中台

中台现为独立数字大屏，不嵌入Agent侧栏。默认访问根地址`/`或`/control-center/`；从大屏的两个入口卡分别进入`/agent/`研究工作台和`/knowledge/`知识库。Agent侧栏与知识库顶栏均提供中台链接。旧的根地址Agent书签需更新为`/agent/`，聊天记录和原业务API不迁移。

Agent的中台/知识库出站链接在新页打开，保留原页未发送草稿和运行界面。知识库有独立HTML/启动代码，无需先进入聊天；关闭知识库管理可返回中台。中台只初始化监控数据，不加载项目、聊天或模型设置。

后端需要使用包含本次静态路由修正的版本；升级前应先让运行任务正常结束，本说明不要求中断现有任务。当前按Vite多页构建共享FastAPI/API/数据存储；尚未拆成三个后端或三个数据库。

## 独立部署地址

构建时可配置`VITE_CONTROL_CENTER_URL`、`VITE_AGENT_URL`、`VITE_KNOWLEDGE_URL`，默认分别为`/control-center/`、`/agent/`、`/knowledge/`；接受无凭据/query/hash的http(s)地址或绝对路径。`VITE_API_BASE_URL`默认`/api/v1`，供应用指定API来源；跨域API的身份与CORS需要另行配置，推荐先用各站同源反向代理，不在本次放宽原安全边界。

`npm --prefix frontend run build`会输出`dist/index.html`、`dist/control-center/index.html`、`dist/agent/index.html`、`dist/knowledge/index.html`与对应应用脚本。前三应用启动边界独立；根地址和control-center是同一中台的两个入口。当前仍共享构建与公共依赖，后续可按此边界分别打包/部署。

## 大屏总览

中台按用户选择采用浅灰底、白色卡片和蓝色主色，提供真实分析运行/等待处理、知识库/资料/READY记录指标，两业务应用入口、任务状态条形图、资料状态环形图与近期任务。布局借鉴[Ant Design的对比层次](https://ant.design/docs/spec/contrast/)与[Grafana的总览到明细组织](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/)。去除网格发光背景，正文与操作14–15px，时间和说明至少12px，提高长期查看的可读性。1920宽屏三列、1280两列、手机单列；任务/资料未选中详情时列表填满可用宽度。

没有采集时间序列时不显示趋势；Token/费用/评测未接入时显示待接入，不填造数据。读取失败保留历史快照并明确标注，首次未知指标显示横线。详细设计与检查见[58.3验收](reviews/2026-11-12-task58-3-console-readability.md)。

## 当前可用

Task61增加“模型与API”页，可直达`/control-center/#models`。在中台配置模型后，Agent与RAG共用同一目录，新增/更新/删除和凭据变更会同步，保留原有选择和草稿。支持现有DeepSeek、OpenAI兼容和Ollama生成模型；Embedding仍由独立版本管理。详见[统一模型目录](model-directory.md)。

Task58增加“知识库运营”页签，任务中心保留原入口与状态口径。

- 同时查看本机 Bio-Agent 分析运行与 RAG 文献解析/索引当前任务。
- 查看来源读取状态、排队/等待/运行记录/失败/待核验计数，按来源与统一状态筛选。
- 点击任务 ID 查看原始状态、当前阶段、QC、记录依据和来源更新时间。
- 每5秒串行刷新，也可手动刷新；读取失败时保留内存中的上次快照，明确提示历史数据。

中台是只读入口，审批、取消和重试继续在原工作流操作。打开中台不销毁原聊天组件/草稿，不发起模型调用、统计分析、文档解析或索引。

## 知识库运营

在独立中台选择“知识运营”可查看目录汇总与版本；需要上传/整理时从大屏进入独立“知识库”。运营页可查看各库资料数和来源状态分布，按库、资料状态、文件名子串或“仅失败记录”筛选；每页25条，可翻页。范围计数只受库选择影响，“符合筛选”包含全部筛选条件；库选择器最多显示500个库，截断时明示，汇总与资料列表仍覆盖全部未删除库。

点击文件名查看原文SHA256、当前与已发布解析revision、解析器版本、已登记索引revision和embedding模型/维度，以及最近登记索引任务。文献READY而重建索引FAILED时两者同时展示；原活动索引可以仍有效。“仅失败记录”同时匹配文献失败或最近索引任务失败，不强行把整个文献改成失败。

资料页每5秒串行刷新。筛选变化取消旧请求并忽略迟到响应；删除选中文献后关闭详情。读取失败保留旧快照但禁用资料选择、移除详情和原文入口，恢复后重新选择。空范围、筛选无结果和请求失败分别提示。

“打开原始PDF”使用原有受控ID接口，点击时重新检查文件哈希。运营页只读取数据库元数据；“READY记录 / 登记版本匹配”不表示本次已校验原文、解析文件、向量库和回答质量。重新处理与上传仍使用侧栏原“知识库”管理。

## 状态如何理解

任务徽标、近期记录、资料状态和图表共用固定配色：完成/READY 绿色，失败红色，运行/解析/索引蓝色，等待/待索引/待核验琥珀色，准备/排队紫色，取消灰色。文字标签始终保留；筛选、刷新和状态顺序变化不会改变颜色。颜色表达来源状态，不构成质量评价。

“来源记录运行中”只说明源存储记录是 RUNNING/PARSING/INDEXING，不证明进程存活。“解析完成”仍等待索引，所以属于“等待处理”。任务没有可信执行开始时间时显示“来源未提供”，不根据文件mtime推算运行时长。

Bio-Agent COMPLETED 通过现有 manifest 与索引一致性检查后显示完成；检查失败显示待核验。此检查不等于重新计算统计结果或重新哈希所有产物。RAG READY 表示知识库存储的状态记录，本页不重新验证全部原文与引用。

损坏索引以待核验占位出现，未知更新时间为null；来源不可读时另一来源仍可见，计数覆盖不完整会显式提示。每个来源最多返回最近500条；截断后筛选和计数仅覆盖本次返回集合。

## API

```text
GET /api/v1/control-center/snapshot
```

响应包含 `observed_at`、`sources`、`tasks`、`counts`。摘要只有内部ID、状态、QC与证据等级等元数据；不返回论文正文、用户目标、filename、文件路径或凭据。只接受本机 Host/Origin，沿用工作台请求边界，不支持注册外部 URL 或执行脚本。

资料运营API：`GET /api/v1/control-center/knowledge`。可选`base_id`为系统UUIDv4、`status`为来源状态枚举、`text`为最长200字符文件名子串、`failed_only`为布尔值、`limit`为1–100（默认25）、`offset`为0–100000。返回库汇总、范围/筛选总数与当前页资料元数据，包含显示文件名，不返回正文、笔记、路径或凭据。不存在/删除库404；目录不可用503固定代码，不泄露原异常。此接口不负责生成chunk预览或重建索引。

RAG只列未删除库/文献的 current_revision 对应任务，旧重试记录由原知识库保存，不在此列表重复计数。Bio运行仍由原RunRepository/manifest持久化，刷新页面或重启服务后重新读取原记录。

## 后续范围

Task57任务中心、Task58知识库运营、Task61统一模型目录与Task60用量/费用台账已实现。用量页为 `/control-center/#usage`，单价/未知数据边界见[使用说明](usage-accounting.md)。2026-11-13用户最终修订：评测回中台，覆盖RAG和Agent；Task59结果中心已实现（`/control-center/#evaluations`），支持RAG协议预检/报告导入、Agent离线回归/报告导入、逐题人工评分和比较，见[评测说明](evaluation-center.md)。下一Task62为有界在线执行。预算硬限额与完整历史阶段时间线未实现。

参见[设计](superpowers/specs/2026-11-12-research-control-center-design.md)、[实施计划](superpowers/plans/2026-11-12-control-center-task57.md)和[验证记录](reviews/2026-11-12-task57-control-center.md)。
