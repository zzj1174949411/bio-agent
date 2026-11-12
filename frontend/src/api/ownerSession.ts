import { ApiClient, ApiError } from './client';

export const OWNER_ACCESS_MESSAGE = '当前浏览器无法访问此聊天的受保护资源，需要恢复访问授权。请在当前浏览器新建聊天，并由本机操作者确认后恢复此聊天；草稿已保留。';
const pending = new WeakMap<ApiClient, Promise<void>>();
// Deduplicate concurrent mounts; each later workspace visit renews the cookie.
export function ensureOwnerSession(api: ApiClient): Promise<void> {
  const existing = pending.get(api);
  if (existing) return existing;
  const promise = (async () => {
    const response = await fetch('/api/v1/workbench/owner-session', {credentials:'same-origin', cache:'no-store'});
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiError(body.detail?.code ?? 'OWNER_SESSION_FAILED', response.status);
    }
  })().finally(() => { pending.delete(api); });
  pending.set(api, promise);
  return promise;
}

export function accessFailure(error: unknown, fallback: string): string {
  if (error instanceof ApiError && ['CONVERSATION_OWNER_CONFLICT', 'KNOWLEDGE_TURN_MISMATCH'].includes(error.code)) {
    return OWNER_ACCESS_MESSAGE;
  }
  if (error instanceof ApiError && error.code === 'CSRF_TOKEN_REQUIRED') return '页面安全校验已失效，请刷新工作台后重试；草稿仍保留在当前页面，请先复制保存。';
  if (error instanceof ApiError && error.code === 'LOCAL_ORIGIN_REJECTED') return '请求未通过同源安全校验，请从本机工作台地址重新打开页面。';
  if (error instanceof ApiError && error.code === 'LOCAL_HOST_REJECTED') return '请求地址未通过本机访问校验，请使用已允许的本机工作台地址。';
  return fallback;
}
