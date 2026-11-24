const messages: Record<string, string> = {
  HARNESS_PROTOCOL_UNSUPPORTED: "当前模型连接无法保留完整工具记录。请为新工具循环选择 DeepSeek 或兼容的模型连接。",
  MODEL_REQUEST_BUDGET_EXCEEDED: "已达到本轮模型请求上限，后续请求已停止。请查看已有结果后再继续。",
  TURN_BUDGET_EXCEEDED: "已达到本轮工具次数或活动时间上限，请查看已记录的状态后再继续。",
  CONTEXT_BUDGET_EXCEEDED: "本次上下文超过输入预算，未向供应商发送请求。请减少待发送内容或另开聊天；自动压缩尚未启用。",
  CONTEXT_HISTORY_TOO_LARGE: "聊天历史超过本次读取上限，已保留原文且未静默截断。请另开聊天继续。",
  MODEL_AUTH_FAILED: "认证或访问权限失败，请检查已保存凭据和该模型的访问权限。",
  MODEL_NOT_CONFIGURED: "请在设置中配置模型并保存凭据。",
  SECRET_STORE_UNAVAILABLE: "系统凭据库不可用，请检查本机凭据服务。",
  MODEL_CONNECTION_FAILED: "模型连接失败，请检查配置地址和连接情况。",
  MODEL_TIMEOUT: "模型请求超时，请稍后重试或检查服务状态。",
  MODEL_PAYMENT_REQUIRED: "供应商返回 HTTP 402，请在供应商后台核对账户和计费状态。",
  MODEL_NOT_FOUND: "供应商返回 HTTP 404，请核对模型名称和 API 路由。",
  MODEL_RATE_LIMITED: "供应商限制请求频率（429），请稍后重试。",
  MODEL_SERVER_ERROR: "供应商服务端错误（5xx），请稍后重试。",
  MODEL_HTTP_ERROR: "模型服务返回其他 HTTP 错误，请检查服务与配置。",
  MODEL_PROTOCOL_UNSUPPORTED: "模型不支持当前请求协议，请核对服务能力。",
  MODEL_ACTION_INVALID: "模型返回的动作格式无效，请重新发送；反复发生时核对工具调用能力。",
  MODEL_OUTPUT_INVALID: "模型输出未通过校验，请重新发送或核对结构化输出能力。",
  MODEL_INTERNAL_ERROR: "模型调用出现内部异常，请保留错误码供诊断后重试。",
  MODEL_UNAVAILABLE: "历史故障原因尚未定位，请检查后续请求的诊断结果。",
  EVIDENCE_STALE: "原文证据已删除或版本已变，请重新检索。",
};

const toolFailures: Record<string, string> = {
  WORKFLOW_ACTIVE_OR_UNKNOWN: "当前工作流仍在处理或等待核对，请先查看它的状态。",
  WORKFLOW_REVISION_CONFLICT: "工作流方案已有新的修订，请按当前方案修改。",
  WORKFLOW_AMENDMENT_NOT_REQUESTED: "请明确说明要修改当前工作流的哪一步。",
  METHOD_EVIDENCE_NOT_SELECTED: "方案引用了本轮未选择的文献证据，请核对后重试。",
  DATASET_NOT_SELECTED: "请在这条对话中选中要分析的数据。",
  TOOL_UNKNOWN: "指定的工具未注册，请选择已支持的方法。",
  TOOL_UNAVAILABLE: "指定的工具当前不可用。可以回复“改用 DESeq2”确认更换方法。",
  TOOL_VERSION_UNAVAILABLE: "当前环境没有匹配的工具版本，请核对版本要求。",
  TOOL_REVISION_CHANGED: "工具配置已变更，请重新确认。",
  TOOL_NOT_VERIFIED: "指定的工具尚未验证可用于此分析。",
  TOOL_INPUT_UNSUPPORTED: "所选方法不支持这种输入。DESeq2 需要原始整数计数。",
};

export const modelFailure = (code?: string | null): string =>
  toolFailures[code ?? ""] ??
  `运行失败：${code || "UNKNOWN_ERROR"}（${messages[code ?? ""] ?? "请核对配置和证据后重试。"}）`;
