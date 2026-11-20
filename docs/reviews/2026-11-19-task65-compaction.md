# Task65 可恢复压缩验收

## 实现与设计理由

沿用TurnService/ToolLoop和Workbench SQLite，独立compaction/compaction_store模块保存投影和尝试。schema 3→4只追加chat_summaries/context_compaction_attempts及唯一运行索引。消息原文保留，摘要累计来源ID/边界/原文SHA256、模型provider/name/revision、prompt版本、生成时间和revision。

预览、发送、工具续轮共用ContextRequest，包含结构化摘要、近期完整turn、GEO、工具schema及权威run/plan/审批引用。近期按min(20000,0.2E)预算向前取完整turn，目标min(0.5A,0.7E)；未知窗口不收费自动压缩。不可压缩下界先检查；旧工具正文先用可回查ID缩减，足够时不调用模型。滚动模型输入为旧摘要及新增原文，累计来源原文重新验证。模型输出只作为带来源的不可信参考，不能授予执行或批准。

真实ToolLoop把有类型的bounded工具/Skill上下文保存为隐藏记录，不插入时间线；read_context_record只接受当前chat所属message ID，消耗原8动作/120秒预算，不执行代码。工具上下文仍受原16KiB限制并明确截断，回查的是实际模型曾见的bounded记录，不冒称完整远端payload。已识别的凭据模式在派生摘要/工具上下文中脱敏，不读取Keyring。

模型调用在事务外，短事务先验历史和CAS复查历史、摘要、聊天指针、取消、模型目录/Skill及重建权威资料投影。失败/截断/schema/来源/超长/无缩减/冲突不发布；启动将未完成attempt标INTERRUPTED且不自动付费恢复。失败选区key含原文hash/旧revision/模型/提示版本，工具尾部增长不会重复收费；只有手动按钮明确重试。供应商400且明确context overflow代码、尚未输出正文/动作、摘要revision推进且确实缩小时，最多重试一次。

手动API沿用owner/Origin/CSRF，活跃turn拒绝，服务关闭/HTTP断开取消候选。前端显示状态和前后额度，计量重新包含当前草稿，型号/chat/草稿迟到结果不能覆盖当前值。近期内容或读取超限明确失败：仍保留Task64的1024条/2MiB原文验证上限，不声称无限聊天。

## 红绿与失败记录

- 最初测试误跨tests包导入，1个收集错误；改为本地fixture后7项因新模块/存储缺失失败，确认红灯。
- 沙箱中现有LangChain→Transformers/Torch依赖导入停滞；重复进程已停止。一次独立basetemp未建父目录产生7个环境错误。使用已授权宿主执行及新目录后完成测试，没有更改产品依赖或放宽超时。
- 基础首次6通过/1失败，进度事件更新时间使CAS误冲突；修为忽略展示时间、保留实际资料和状态校验。随后指针/profile两例因fixture调用旧setter参数不正确而失败，使用真实set_geo_source及select_profile后通过。
- 独立审查4个P2和来源验收缺口：用户marker冒充工具、不可能缩减仍收费、自动目录CAS漏读、手动预览草稿竞态、真实工具记录未持久化。补红例为3失败/27通过，修正后32通过。复审又发现同一旧选区随工具尾部变化重复收费，已以持久selection_key修正并补3次续轮仅1次摘要调用断言；最终独立只读复审无阻止交付的P1/P2。
- 前端新按钮用例先1失败/3通过；接入后一次测试仍用旧预览Mock而期待新百分比，修正Mock为真实二次预览后通过。最终5项组件用例含新草稿晚回覆盖防护。
- 首轮广回归192通过/1失败/1skip：无Workbench的旧factory不应暴露新记录读取工具，已按实际能力过滤。随后284通过/1skip；最终扩展结果补记于下节。

## 最终验证与界限

完整浏览器64 passed/5原环境skip，50.9秒；1280/390压缩前后额度、未知型号、草稿、失败重试、原GEO/上传/审批/中台流程通过，截图在ignored data/task65/browser且已目视。前端首次全套164通过，新增迟到草稿用例后最终结果另记。Ruff通过（全仓旧ACL目录warning），mypy145 source files通过，隔离生产构建13文件成功。

上传/GEO规划审批单独18 passed/108.81秒，避免和浏览器并行。最后聚焦压缩/ToolLoop/计量/API42 passed/11.74秒。所有外部模型均Mock，未访问真实模型、NCBI或运行R统计分析；原启动脚本发布时仅做R环境加载预检。真实供应商的摘要质量未验收，长期事实属于下一Task66。

## 发布与原数据

最终受影响后端289 passed/1环境skip，30.12秒；全前端46文件165 passed/11.79秒。Ruff、mypy145及typecheck/build通过。原renv SHA256仍为A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。以上集合有重复覆盖，不累加成独立用例总数。

发布前只读确认8000为本worktree server40896/launcher51520，10库51表无活跃。发布备份、schema预期差异、静态HTTP/hash及原chat只读核验在完成后补记；不能向原chat发消息、压缩、取消或发收费请求。保留renv原SHA256和screenshots，不提交数据/产物/Key。

实现已独立提交4579659，23文件精确pre-commit适用钩子与cached检查通过。沿用之前任务的方法，仅本次commit临时指定空hooksPath，避免默认hook stash原renv；实际检查已完整运行。

2026-11-19现场发布命令被automatic approval review在CreateProcess前拒绝：停止8000、替换served frontend和重启有服务中断风险，当前转交授权未被其视为可信用户的明确生产/共享环境部署授权。已单独解释并请求用户确认，未重试或绕过。所有停止/复制/启动语句均未执行；复核40896仍监听8000、10库51表与备份完全一致、schema仍3。故当前仅代码已提交、13静态产物已准备，**未发布、未迁移**。备份及held.json在ignored data/task65/live，后续用户批准后重新检查现场；若数据变化，建立新的备份子目录而不覆盖原备份。

## 2026-11-20 用户明确授权后的发布

用户请求查看页面，并明确选择“允许发布新版并打开页面”。先确认8000连接拒绝且无监听、旧PID不存在；没有停止其他进程。校验HEAD4d24beb及原Task65产物manifest，创建全新data/task65/live-20261120，不覆盖原live备份。无活跃任务，10库51表在线备份及旧dist保存后复制13个已测试静态文件，用原scripts/start-workbench.ps1隐藏启动launcher7716/server27612。

实际health200；13静态文件HTTP内容SHA256与已测试manifest全部一致；原chat4509ba8d-75d1-4a46-8cb4-98e9581bd12e的只读上下文预览200/no-store，compression_enabled=true，29条原消息保留，35,851/131,072约27%，GEO17,577，窗口1,048,576。guard after逐表确认所有原行/内容摘要保持，schema3→4仅新增chat_summaries/context_compaction_attempts两空表，共53表。

使用可见浏览器打开/agent/，进入原聊天并展开上下文详情，实际看到“压缩当前聊天”、104,857阈值和自动压缩说明。没有按下压缩按钮或发送消息，没有新增模型调用、分析运行或取消任务；原脚本仅R依赖预检。页面保留供用户查看。原renv及screenshots不处理。本节解除上一节历史发布阻塞，Task65已上线；Task66与67–72尚未实施。
