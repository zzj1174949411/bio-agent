# Task62 中台真实评测执行

用户2026-11-17要求删除首页多余“后续接入”卡片并实现功能。此次只做62：真实RAG/Agent有界执行，保留59结果评审与60记账。用户已授权实现，开发/自动验收全用Mock；不擅自启动收费模型评测。

页面选择目标、共享目录模型、协议文件、split/模式，以及总调用数、每题输入UTF-8字节/输出Token上限。点击预检读取固定模型修订/协议/题目数；明确点击启动才排队，服务端按原预检hash复核。最多一个运行和一个等待；同一启动幂等ID不重复计费。每题最多一个请求，无自动重试；最多100题/100次、每题60秒、整场30分钟。额度在发请求前保留，失败/取消不退额度。字节上限与输出上限不是人民币硬预算；费用依现有价格版本估算，未知不冒充0。

RAG直接复用AnswerService及EvaluationControls，冻结语料、parse/index、Wiki generation、模型与生成配置，不把参考事实/rubric送入模型；模式支持rag/wiki/hybrid。页面每行一题可生成rag-live.v1 unlabelled题集并冻结所选知识库当前READY文档，亦可载入标准literature-eval.v1。标准协议按split选题；简易题集与Agent整集运行，split只作标记。既有已证明上限的DeepSeek/OpenAI模型继续限制，Ollama不擅自放宽RAG既有协议。模型设置支持明确保存thinking=disabled，满足现有DeepSeek评测限制。

Agent使用真实ConfiguredChatFactory及同一动作解析，传入问题与可选合成dataset IDs，不把参考事实/评分标准送入模型。只记录回答与结构化动作，不执行MCP/GEO/R/分析。模型端约束在BaseChatModel上绑定，避免丢失工具参数和回调；DeepSeek/OpenAI沿用已证明控制，Ollama Agent可通过本地num_predict/think=false及输入字节界限执行。题目/输出不超过既有消息界限；自动检查仅核对指定预期动作，最终质量仍人工评审。

独立持久化job保存冻结请求、状态、当前题、完整NOT_RUN分母、已保留调用数、结果ID。取消中断当前请求并取消所属RAG Ask，剩余题保持NOT_RUN；迟到结果不得覆盖取消。重启标INTERRUPTED，不自动继续付费。终态结果进入59评审库，失败/取消/未运行不当成功。60记录真实请求，evaluation_id将调用关联至评测job，避免内部问答/聊天scope覆盖来源。

接口沿用Host/Origin/CSRF、只收JSON不收脚本/服务器路径。错误固定代码，异常正文与Key不存储。启动/取消、详情/列表、模型价格及输出参数通过Mock与HTTP请求体验证；宽窄屏实际验证。实现独立提交后确认无活跃任务、备份、统一发布并亲验页面。

控制依据：现有evaluation_limits.py以及DeepSeek Chat Completions官方max_tokens/thinking文档（https://api-docs.deepseek.com/api/create-chat-completion/）、Ollama Chat options/think文档（https://docs.ollama.com/api/chat）。未知兼容服务不冒充已验证的硬限制。
