import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthPage } from '@/components/AuthPage';

const { signIn } = vi.hoisted(() => ({ signIn: vi.fn() }));
vi.mock('@/hooks/AuthContext', () => ({
  useAuth: () => ({ signIn, fabricAuthEnabled: true, error: null }),
}));
vi.mock('@/services/rayfinClient', () => ({
  getFabricConnectionInfo: () => ({
    workspaceId: 'workspace', itemId: 'item', tenantId: 'owning-tenant',
    portalUrl: 'https://app.fabric.microsoft.com',
  }),
}));
beforeEach(() => vi.clearAllMocks());

describe('native Fabric sign-in screen', () => {
  it('does not launch authentication on mount and links to the owning tenant', () => {
    render(<AuthPage />);
    expect(signIn).not.toHaveBeenCalled();
    expect(screen.getByRole('link', { name: /registre dans le portail/ })).toHaveAttribute(
      'href', 'https://app.fabric.microsoft.com/groups/workspace/appbackends/item?ctid=owning-tenant',
    );
    expect(screen.getByText(/Run and interact \/ Execute/)).toBeInTheDocument();
  });
  it('surfaces the native sign-in error after an explicit user click', async () => {
    signIn.mockRejectedValue(new Error('POPUP_BLOCKED: autoriser le navigateur natif.'));
    render(<AuthPage />);
    await userEvent.click(screen.getByRole('button', { name: /Sign in with Microsoft/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('POPUP_BLOCKED');
    expect(signIn).toHaveBeenCalledOnce();
  });
});
