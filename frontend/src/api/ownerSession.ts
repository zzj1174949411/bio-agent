import { ApiClient, ApiError } from './client';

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
  if (error instanceof ApiError && error.code === 'KNOWLEDGE_TURN_MISMATCH') return '资源关联校验失败，请重新选择当前聊天的资料；草稿已保留。';
  if (error instanceof ApiError && error.code === 'CONVERSATION_OWNER_CONFLICT') return '工作台版本需要更新，请刷新页面；草稿已保留，请先复制保存。';
  if (error instanceof ApiError && error.code === 'CONVERSATION_NOT_FOUND') return '聊天已不存在，请刷新聊天列表；草稿已保留。';
  if (error instanceof ApiError && error.code === 'CSRF_TOKEN_REQUIRED') return '页面安全校验已失效，请刷新工作台后重试；草稿仍保留在当前页面，请先复制保存。';
  if (error instanceof ApiError && error.code === 'LOCAL_ORIGIN_REJECTED') return '请求未通过同源安全校验，请从本机工作台地址重新打开页面。';
  if (error instanceof ApiError && error.code === 'LOCAL_HOST_REJECTED') return '请求地址未通过本机访问校验，请使用已允许的本机工作台地址。';
  return fallback;
}
