import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { ApiClient } from '../api/client';
import { ServerAuthGate } from './ServerAuthGate';

function makeApi(overrides: Partial<Record<string, unknown>> = {}): ApiClient {
  return {
    setCsrfToken: vi.fn(),
    authStatus: vi.fn().mockResolvedValue({
      deploy_mode: 'local',
      authenticated: false,
      user: null,
      csrf_token: null,
    }),
    authLogin: vi.fn().mockResolvedValue({
      user: {
        user_id: 'u1',
        username: 'admin',
        role: 'admin',
        is_active: true,
        created_at: '2026-12-27T00:00:00Z',
      },
      csrf_token: 'session-csrf-token',
      expires_at: '2026-12-28T00:00:00Z',
    }),
    authLogout: vi.fn().mockResolvedValue({ status: 'logged_out' }),
    ...overrides,
  } as unknown as ApiClient;
}

describe('ServerAuthGate', () => {
  it('renders children immediately in local mode without showing a login form', async () => {
    const api = makeApi();
    render(
      <ServerAuthGate api={api}>
        {() => <div data-testid="app-content">Local Workbench Ready</div>}
      </ServerAuthGate>,
    );
    await waitFor(() => {
      expect(screen.getByTestId('app-content')).toBeInTheDocument();
    });
    expect(screen.queryByRole('button', { name: /登录/ })).not.toBeInTheDocument();
  });

  it('blocks unauthenticated users in server mode until login succeeds and syncs CSRF token', async () => {
    const api = makeApi({
      authStatus: vi.fn().mockResolvedValue({
        deploy_mode: 'server',
        authenticated: false,
        user: null,
        csrf_token: null,
      }),
    });
    render(
      <ServerAuthGate api={api}>
        {({ user }) => <div data-testid="app-content">Welcome {user?.username}</div>}
      </ServerAuthGate>,
    );

    await waitFor(() => {
      expect(screen.getByLabelText('用户名')).toBeInTheDocument();
    });
    expect(screen.queryByTestId('app-content')).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('用户名'), { target: { value: 'admin' } });
    fireEvent.change(screen.getByLabelText('密码'), { target: { value: 'StrongPass!2026' } });
    fireEvent.click(screen.getByRole('button', { name: /登录工作台/ }));

    await waitFor(() => {
      expect(screen.getByTestId('app-content')).toHaveTextContent('Welcome admin');
    });
    expect(api.setCsrfToken).toHaveBeenCalledWith('session-csrf-token');
  });
});
