import { expect, test, vi } from 'vitest';
import { ensureOwnerSession, accessFailure } from './ownerSession';
import { ApiClient, ApiError } from './client';

test('initializes same-origin ownership before resource loading and retries failed initialization', async () => {
  const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }));
  const api = new ApiClient();
  await Promise.all([ensureOwnerSession(api), ensureOwnerSession(api)]);
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(fetcher).toHaveBeenCalledWith('/api/v1/workbench/owner-session', expect.objectContaining({credentials:'same-origin', cache:'no-store'}));
  fetcher.mockRejectedValueOnce(new TypeError('offline'));
  await expect(ensureOwnerSession(api)).rejects.toThrow('offline');
  await ensureOwnerSession(api);
  fetcher.mockRestore();
});

test('authorization failures have recovery guidance; network failures keep connection guidance', () => {
  expect(accessFailure(new ApiError('CONVERSATION_OWNER_CONFLICT',409),'连接失败')).toContain('需要恢复访问授权');
  expect(accessFailure(new ApiError('KNOWLEDGE_TURN_MISMATCH',403),'连接失败')).toContain('需要恢复访问授权');
  expect(accessFailure(new TypeError('offline'),'连接失败')).toBe('连接失败');
});

test('Origin and CSRF failures explain browser safety checks rather than owner recovery', () => {
  expect(accessFailure(new ApiError('LOCAL_ORIGIN_REJECTED',403),'fallback')).toContain('同源');
  expect(accessFailure(new ApiError('CSRF_TOKEN_REQUIRED',403),'fallback')).toContain('刷新');
  expect(accessFailure(new ApiError('LOCAL_HOST_REJECTED',403),'fallback')).toContain('本机');
  expect(accessFailure(new ApiError('OTHER_FORBIDDEN',403),'fallback')).toBe('fallback');
});
