import { useState } from 'react';

import { useAuth } from '@/hooks/AuthContext';
import { getFabricConnectionInfo } from '@/services/rayfinClient';

const msLogo = (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    width="16"
    height="16"
    viewBox="0 0 21 21"
    className="mr-2"
  >
    <rect x="1" y="1" width="9" height="9" fill="#f25022" />
    <rect x="11" y="1" width="9" height="9" fill="#7fba00" />
    <rect x="1" y="11" width="9" height="9" fill="#00a4ef" />
    <rect x="11" y="11" width="9" height="9" fill="#ffb900" />
  </svg>
);

export function AuthPage() {
  const { signIn, fabricAuthEnabled, error: authError } = useAuth();
  const connection = getFabricConnectionInfo();
  const portal = new URL(connection.portalUrl ?? 'https://app.fabric.microsoft.com');
  portal.pathname = `/groups/${connection.workspaceId}/appbackends/${connection.itemId}`;
  if (connection.tenantId) portal.searchParams.set('ctid', connection.tenantId);
  // Seed from the context so on-load sign-in errors are shown too.
  const [error, setError] = useState<string | null>(authError);
  const [isLoading, setIsLoading] = useState(false);

  const handleSignIn = async () => {
    setError(null);
    setIsLoading(true);

    try {
      await signIn();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to sign in.');
    } finally {
      setIsLoading(false);
    }
  };

  const buttonLabel = isLoading
    ? fabricAuthEnabled
      ? 'Opening Fabric...'
      : 'Signing in...'
    : 'Sign in with Microsoft';

  return (
    <div className="relative min-h-screen flex flex-col overflow-hidden bg-gradient-to-br from-blue-50 via-white to-indigo-50">
      {/* Decorative background shapes */}
      <div className="pointer-events-none absolute -top-24 -right-24 h-96 w-96 rounded-full bg-blue-100/50 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 -left-32 h-[500px] w-[500px] rounded-full bg-indigo-100/40 blur-3xl" />

      <div className="relative flex flex-1 items-center justify-center p-4">
        <div className="w-full max-w-sm">
          <div className="rounded-3xl border border-white/60 bg-white/80 p-8 shadow-xl backdrop-blur-sm">
            <div className="mb-8 text-center">
              <h1 className="text-2xl font-bold text-gray-900">Registre des paramètres Box Radar</h1>
              <p className="mt-2 text-sm text-gray-500">
                Application interne · connexion SSO Fabric requise.
              </p>
            </div>

            <button
              type="button"
              onClick={handleSignIn}
              disabled={isLoading}
              className="flex w-full items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 px-4 py-3 text-sm font-medium text-white shadow-md shadow-blue-600/25 transition-all hover:shadow-lg hover:shadow-blue-600/30 hover:brightness-110 disabled:opacity-50 disabled:shadow-none"
            >
              {msLogo}
              {buttonLabel}
            </button>

            {error && (
              <p role="alert" className="mt-3 text-center text-sm text-red-600">{error}</p>
            )}
            {!error && authError && <p role="alert">{authError}</p>}
            <p className="mt-4 text-sm">
              Dans le portail Fabric, la session est transmise par la fenêtre hôte.
              Sinon, cliquez sur le bouton de connexion : aucune fenêtre ne s’ouvre automatiquement.
            </p>
            <p className="text-sm">
              Si le navigateur interne bloque la connexion, ouvrez le
              {' '}<a className="underline" href={portal.toString()} target="_blank" rel="noreferrer">
                registre dans le portail Fabric
              </a>{' '}depuis votre navigateur habituel avec le compte du tenant indiqué ci-dessous.
            </p>
            <details className="text-sm">
              <summary>Connexion et permission requises</summary>
              <p>Tenant : <code>{connection.tenantId ?? 'non fourni par le déploiement'}</code></p>
              <p>Workspace : <code>{connection.workspaceId}</code></p>
              <p>Élément : <code>{connection.itemId}</code></p>
              <p>Permission : Run and interact / Execute sur cet élément.
                Le SSO Fabric natif ne demande pas une nouvelle inscription Entra.
                Les rôles auteur/activation du registre sont attribués séparément.</p>
              <p>Aucun jeton n’est à saisir, copier ou conserver dans cette interface.</p>
            </details>
          </div>
        </div>
      </div>
    </div>
  );
}
