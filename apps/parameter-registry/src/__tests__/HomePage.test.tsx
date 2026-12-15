import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { HomePage } from '@/pages/HomePage';
import initialPolicy from '../initial-policy.json';

const { client, auth } = vi.hoisted(() => ({
  client: {
    functions: {
      registryCapabilities: { invoke: vi.fn() },
      createPolicyDraft: { invoke: vi.fn() },
      activatePolicy: { invoke: vi.fn() },
    },
    data: {
      RegistryPolicy: { select: vi.fn() },
      RegistryActivation: { select: vi.fn() },
    },
  },
  auth: { user: { id: 'sso-subject', email: 'nora@example.test', name: 'Nora' }, signOut: vi.fn() },
}));
vi.mock('@/services/rayfinClient', () => ({ getRayfinClient: () => client }));
vi.mock('@/hooks/AuthContext', () => ({ useAuth: () => auth }));

function query(result: unknown[] | Error) {
  return { orderBy: () => ({ first: () => ({
    execute: () => result instanceof Error ? Promise.reject(result) : Promise.resolve(result),
  }) }) };
}
beforeEach(() => {
  vi.clearAllMocks();
  client.functions.registryCapabilities.invoke.mockResolvedValue({
    subject: auth.user.id, canAuthor: false, canActivate: false,
  });
  client.data.RegistryPolicy.select.mockReturnValue(query([]));
  client.data.RegistryActivation.select.mockReturnValue(query([]));
});

describe('registry read diagnostics', () => {
  it('shows real version data and the SSO subject even when Functions is unavailable', async () => {
    client.functions.registryCapabilities.invoke.mockRejectedValue(new Error('FUNCTIONS_UNAVAILABLE'));
    client.data.RegistryPolicy.select.mockReturnValue(query([{
      id: 'policy-1', version: '2026-12-15.v1', payload: JSON.stringify(initialPolicy),
      sha256: 'hash', createdAt: '2026-12-15', actor: 'author', provenance: 'source',
    }]));
    render(<HomePage />);
    expect(await screen.findByText(/2026-12-15.v1 · NON ACTIVE/)).toBeInTheDocument();
    expect(screen.getByText('sso-subject')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Fonctions / rôles');
    expect(screen.getByRole('button', { name: /Créer une nouvelle version/ })).toBeDisabled();
  });

  it('does not claim there is no active policy when activation reads fail', async () => {
    client.data.RegistryActivation.select.mockReturnValue(query(new Error('DATA_FORBIDDEN')));
    client.data.RegistryPolicy.select.mockReturnValue(query([{
      id: 'policy-1', version: '2026-12-15.v1', payload: JSON.stringify(initialPolicy),
      sha256: 'hash', createdAt: '2026-12-15', actor: 'author', provenance: 'source',
    }]));
    render(<HomePage />);
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Lecture des activations'));
    expect(screen.getByText(/Version active non vérifiée/)).toBeInTheDocument();
    expect(screen.queryByText(/Aucune version active/)).not.toBeInTheDocument();
    expect(screen.getByText(/2026-12-15.v1 · ACTIVATION NON VÉRIFIÉE/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Activer à partir/ })).toBeDisabled();
  });

  it('explains separately that native Fabric access does not grant application author roles', async () => {
    render(<HomePage />);
    expect(await screen.findByText(/Mode lecture seule/)).toHaveTextContent('aucun rôle auteur');
    expect(screen.getByText(/Aucune version active/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Créer une nouvelle version/ })).toBeDisabled();
  });
});
