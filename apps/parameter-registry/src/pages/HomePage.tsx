import { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '@/hooks/AuthContext';
import { getRayfinClient } from '@/services/rayfinClient';
import initialPolicy from '@/initial-policy.json';

type Version = {
  id: string; version: string; payload: string; sha256: string;
  createdAt: Date | string; actor: string; provenance: string;
};
type Activation = {
  id: string; revision: number; policyId: string; activatedAt: Date | string;
  actor: string; reason: string;
};

export function HomePage() {
  const { signOut, user } = useAuth();
  const [capabilities, setCapabilities] = useState({
    subject: '', canAuthor: false, canActivate: false,
  });
  const [versions, setVersions] = useState<Version[]>([]);
  const [events, setEvents] = useState<Activation[]>([]);
  const [revision, setRevision] = useState<number | null>(null);
  const [policyJson, setPolicyJson] = useState(JSON.stringify(initialPolicy, null, 2));
  const [provenance, setProvenance] = useState('');
  const [reason, setReason] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [capabilitiesLoaded, setCapabilitiesLoaded] = useState(false);
  const [policiesLoaded, setPoliciesLoaded] = useState(false);
  const [activationsLoaded, setActivationsLoaded] = useState(false);
  const refreshCounter = useRef(0);

  const refresh = useCallback(async () => {
    const request = ++refreshCounter.current;
    setCapabilitiesLoaded(false);
    setPoliciesLoaded(false);
    setActivationsLoaded(false);
    setCapabilities({ subject: '', canAuthor: false, canActivate: false });
    setRevision(null);
    setVersions([]);
    setEvents([]);
    const client = getRayfinClient();
    const [roles, policies, activations] = await Promise.allSettled([
      client.functions.registryCapabilities.invoke(),
      client.data.RegistryPolicy.select([
        'id', 'version', 'payload', 'sha256', 'createdAt', 'actor', 'provenance',
      ]).orderBy({ createdAt: 'desc' }).first(100).execute(),
      client.data.RegistryActivation.select([
        'id', 'revision', 'policyId', 'activatedAt', 'actor', 'reason',
      ]).orderBy({ revision: 'desc' }).first(100).execute(),
    ]);
    if (request !== refreshCounter.current) return;
    const errors: string[] = [];
    if (roles.status === 'fulfilled') {
      setCapabilities(roles.value);
    } else {
      setCapabilities({ subject: '', canAuthor: false, canActivate: false });
      errors.push(`Fonctions / rôles : ${String(roles.reason)}`);
    }
    if (policies.status === 'fulfilled') {
      setVersions(policies.value);
    } else {
      setVersions([]);
      errors.push(`Lecture des versions : ${String(policies.reason)}`);
    }
    if (activations.status === 'fulfilled') {
      setEvents(activations.value);
      setRevision(activations.value[0]?.revision ?? 0);
    } else {
      setEvents([]);
      setRevision(null);
      errors.push(`Lecture des activations : ${String(activations.reason)}`);
    }
    setCapabilitiesLoaded(roles.status === 'fulfilled');
    setPoliciesLoaded(policies.status === 'fulfilled');
    setActivationsLoaded(activations.status === 'fulfilled');
    setError(errors.join('\n'));
  }, []);

  useEffect(() => {
    const counter = refreshCounter;
    refresh().catch((err) => setError(String(err)));
    return () => { counter.current++; };
  }, [refresh, user?.id]);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    setMessage('');
    try { await action(); await refresh(); }
    catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { setBusy(false); }
  }

  return (
    <main>
      <header>
        <div><p className="eyebrow">Box Radar · Nora · Fabric Apps</p><h1>Registre des paramètres</h1></div>
        <button onClick={() => void signOut().catch((err) => setError(String(err)))}>Se déconnecter</button>
      </header>
      <p>Versions immuables · aucune écriture dans la base des colis · SSO Fabric</p>
      <p>Session SSO : {user?.email || user?.name || 'utilisateur authentifié'}.
        Identité conservée en mémoire uniquement.</p>
      {error && <p role="alert" className="error">{error}</p>}
      {message && <p role="status">{message}</p>}
      <section>
        <h2>Version active</h2>
        <p>{revision === null ? 'Version active non vérifiée — consulter les erreurs de lecture.' : revision === 0
          ? 'Aucune version active — le moteur doit refuser le mode production.'
          : `Révision ${revision} · ${versions.find((v) => v.id === events[0]?.policyId)?.version ?? events[0]?.policyId}`}</p>
        <button disabled={busy} onClick={() => void perform(async () => {})}>Actualiser</button>
        <p>Vos droits : {!capabilitiesLoaded ? 'non vérifiés' : capabilities.canAuthor ? 'auteur' : 'lecteur'}
          {capabilities.canActivate ? ' · activation' : ''}</p>
        <details><summary>Identifiant SSO pour attribution contrôlée des rôles</summary>
          <code>{capabilities.subject || user?.id || 'Non disponible'}</code>
          <p>Ce sujet provient de votre session SSO. Communiquer cet identifiant au responsable
            du registre pour vérifier puis attribuer les rôles ; aucun rôle n’est auto-attribué.</p>
        </details>
        {capabilitiesLoaded && !capabilities.canAuthor && !capabilities.canActivate &&
          <p>Mode lecture seule : aucun rôle auteur ou activation n’est attribué à cette session.
            L’accès au portail Fabric ne confère pas automatiquement ces rôles applicatifs.</p>}
        <p>Lectures vérifiées : versions {policiesLoaded ? 'OK' : 'non vérifiées'} ;
          activations {activationsLoaded ? 'OK' : 'non vérifiées'} ;
          fonctions/rôles {capabilitiesLoaded ? 'OK' : 'non vérifiés'}.</p>
      </section>
      <section>
        <h2>Créer un brouillon</h2>
        <p>Le JSON ci-dessous est une proposition initiale, pas une version publiée.
          Les tarifs et le calendrier restent explicitement non configurés.</p>
        <label htmlFor="policy">Paramètres JSON (4000 caractères maximum)</label>
        <textarea id="policy" rows={22} maxLength={4000} value={policyJson}
          onChange={(event) => setPolicyJson(event.target.value)} />
        <label htmlFor="provenance">Provenance réelle et motif de la nouvelle version</label>
        <input id="provenance" maxLength={1000} value={provenance}
          onChange={(event) => setProvenance(event.target.value)} />
        <button disabled={busy || !capabilities.canAuthor || !provenance.trim()}
          onClick={() => void perform(async () => {
            const result = await getRayfinClient().functions.createPolicyDraft.invoke({ policyJson, provenance });
            setSelectedId(result.id);
            setMessage(`Brouillon ${result.version} créé ; aucune activation effectuée.`);
          })}>Créer une nouvelle version immuable</button>
      </section>
      <section>
        <h2>Activer une version existante</h2>
        <p>L’activation ajoute un événement d’audit. Une révision concurrente impose une actualisation.
          Réactiver une ancienne version constitue un retour arrière audité.</p>
        <label htmlFor="version">Version à activer</label>
        <select id="version" value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>
          <option value="">Choisir une version</option>
          {versions.map((version) => <option key={version.id} value={version.id}>{version.version}</option>)}
        </select>
        <label htmlFor="reason">Motif de l’activation (ne pas inventer d’approbation)</label>
        <input id="reason" maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} />
        <button disabled={busy || !capabilities.canActivate || !selectedId || !reason.trim() || revision === null}
          onClick={() => void perform(async () => {
            if (revision === null) throw new Error('Actualiser le registre.');
            const result = await getRayfinClient().functions.activatePolicy.invoke({
              policyId: selectedId, expectedRevision: revision, reason,
            });
            setMessage(`Activation enregistrée, révision ${result.revision}.`);
          })}>Activer à partir de la révision {revision ?? 'inconnue'}</button>
      </section>
      <section>
        <h2>Versions et preuves (100 plus récentes)</h2>
        {versions.map((version) => <details key={version.id}>
          <summary>{version.version} · {!activationsLoaded ? 'ACTIVATION NON VÉRIFIÉE'
            : version.id === events[0]?.policyId ? 'ACTIVE' : 'NON ACTIVE'}</summary>
          <p>{String(version.createdAt)} · sujet {version.actor}</p>
          <p>{version.provenance}</p><p>SHA-256 : <code>{version.sha256}</code></p>
          <pre>{JSON.stringify(JSON.parse(version.payload), null, 2)}</pre>
        </details>)}
        <h3>Activations (100 plus récentes)</h3>
        <ol>{events.map((event) => <li key={event.id}>
          Révision {event.revision} · version {event.policyId} · {String(event.activatedAt)}
          <br />Sujet {event.actor} · {event.reason}
        </li>)}</ol>
      </section>
    </main>
  );
}
