# Task61 统一模型目录与应用同步

用户已批准用量方案并追加中台统一API/模型管理，Agent与RAG直接共用模型；评测迁入RAG。本轮先实现模型目录这一编号任务，再做Task60用量台账，原59/62评测归RAG另行设计。

设计：复用既有ModelProfileStore/API/keyring与无凭据快照，中台新增模型与API页。Agent与RAG Wiki读取同一目录，完整翻页；保存/编辑/删除/凭据变更后发不含配置/Key的目录变更信号，同源页面即时刷新，焦点和30秒串行轮询兜底。选择保持原ID，删除后不自动切换模型；编辑表单固定原修订号，外部刷新保留草稿。现有生成模型（DeepSeek/OpenAI兼容/Ollama）共用，Embedding仍用独立固定E5版本，不把聊天模型当向量模型。

已经发出的调用沿原快照，后续调用重新经过既有profile/credential检查；不承诺删除/清Key后旧任务还能继续，不将秘密复制到浏览器或同步事件。连接探测只由用户明确点击。本次保持同后端，未来三后端拆分需中央模型调用服务和服务身份，不向各端分发供应商Key。

文件：新增api/modelDirectoryEvents.ts、features/models/modelDirectory.ts及测试、features/control-center/ModelCenter.tsx/model-center.css及测试；修改api/client.ts（完整目录/成功变更通知）、api/types.ts（凭据库错误状态）、App.tsx（目录hook，不改侧栏）、KnowledgeWiki.tsx（同步与预检失效）、Dashboard.tsx/dashboard.css（新页签）（中台#models深链）、对应组件/API/浏览器测试；本计划、设计、review、指南与进度。

- [x] 新目录hook/中台CRUD失败测试，分页/变更通知失败测试，外部变更保留编辑草稿。
- [x] 实现共享目录、中台配置与应用接入；删除已选模型不自动替换，Wiki预检在模型修订变化后失效。
- [x] 全量前端/typecheck/build；模型/入口/状态/目录浏览器；模型API后端回归（Mock和临时库），截图检查。
- [x] 与统筹协调最新App最小补丁、进度/Git/构建窗口。精确暂存、pre-commit/cached检查，提交含任务61编号的本地commit；保留renv/其他任务，不push/merge、不真实探测或模型调用。

47.1当前持有共享写入窗口，本任务先在ignored data/task61/draft开发和验证；收到释放后基于最新文件合并，禁止覆盖旧App。

最终：47.1完成现场并提交bae135d后释放窗口，只最小合并目录改动。共享40文件123测试/typecheck/build通过，模型API50通过；完整隔离浏览器47通过5环境开关跳过，最终共享定向7通过；真实三端均相同3模型、写请求0。精确22文件，pre-commit/cached与最终commit见Git/review。下一60另行设计，不继续评测实现。
