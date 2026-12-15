import { act, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { AuthProvider, useAuth } from '@/hooks/AuthContext';
import type { AuthUser, IAuthService } from '@/services/IAuthService';

const stubAuthService: IAuthService = {
  fabricAuthEnabled: false,
  async signIn() {
    return { id: 'u1', email: 'dev@contoso.com', name: 'dev' };
  },
  async signOut() {},
  async getCurrentUser() {
    return null;
  },
  async initEmbeddedAuth() {
    return null;
  },
};

describe('AuthProvider', () => {
  it('renders children once initial auth check completes', async () => {
    render(
      <AuthProvider authService={stubAuthService}>
        <div data-testid="content">ready</div>
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('content')).toHaveTextContent('ready');
    });
  });

    it('awaits native embedded identity before exposing a user, without opening sign-in', async () => {
      let finish!: (user: AuthUser) => void;
      const signIn = vi.fn(stubAuthService.signIn);
      const service = {
        ...stubAuthService, signIn,
        initEmbeddedAuth: () => new Promise<AuthUser>((resolve) => { finish = resolve; }),
      };
      function Probe() {
        const state = useAuth();
        return <p>{state.loading ? 'initializing' : state.user?.id ?? 'signed-out'}</p>;
      }
      render(<AuthProvider authService={service}><Probe /></AuthProvider>);
      expect(screen.getByText('initializing')).toBeInTheDocument();
      await act(async () => finish({ id: 'embedded-subject', email: 'nora@example.test', name: 'Nora' }));
      expect(screen.getByText('embedded-subject')).toBeInTheDocument();
      expect(signIn).not.toHaveBeenCalled();
    });

    it('updates the visible identity when the SDK invalidates the session and unsubscribes', async () => {
      let listener!: (user: AuthUser | null) => void;
      const unsubscribe = vi.fn();
      const service = {
        ...stubAuthService,
        getCurrentUser: stubAuthService.signIn,
        onSessionChange: (callback: typeof listener) => { listener = callback; return unsubscribe; },
      };
      function Probe() {
        const state = useAuth();
        return <p>{state.loading ? 'initializing' : state.isAuthenticated ? state.user?.id : 'signed-out'}</p>;
      }
      const rendered = render(<AuthProvider authService={service}><Probe /></AuthProvider>);
      await screen.findByText('u1');
      act(() => listener(null));
      expect(screen.getByText('signed-out')).toBeInTheDocument();
      rendered.unmount();
      expect(unsubscribe).toHaveBeenCalledOnce();
    });
});
