import { useRef, useState } from "react";
import { request, type SimulationPlan } from "./api";
import "./ChatPanel.css";

interface Draft {
  client_name: string; place: string; longitude: number; latitude: number; weight_kg: number;
  length_cm: number; width_cm: number; height_cm: number; reference: string;
}
interface Line { from: "user" | "agent"; text: string }
type Proposal =
  | { status: "proposed"; plan: SimulationPlan }
  | { status: "alternative-date-to-confirm" | "unavailable"; detail: string; reasons: string[];
      alternative?: { date: string; detail: string; within_declared_window: boolean } | null };

const welcome: Line = { from: "agent", text:
  "Bonjour, je suis l’agent de la tour de contrôle. Décrivez un enlèvement : « Ajoute le client Dupont, enlèvement à Montrouge, 8 kg ». " +
  "Je prépare la demande, vous la validez, puis j’interroge la tournée des camions." };

export function ChatPanel({ plan, onPickupPlan }: {
  plan?: SimulationPlan; onPickupPlan: (plan: SimulationPlan) => void;
}) {
  const [open, setOpen] = useState(false);
  const [lines, setLines] = useState<Line[]>([welcome]);
  const [text, setText] = useState("");
  const [draft, setDraft] = useState<Draft>();
  const [maxDetour, setMaxDetour] = useState("5000");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const say = (line: Line) => {
    setLines(items => [...items, line]);
    setTimeout(() => end.current?.scrollIntoView({ block: "end" }), 0);
  };
  const detourValid = Number.isSafeInteger(Number(maxDetour)) && Number(maxDetour) >= 0 && Number(maxDetour) <= 2_000_000;

  async function send() {
    const message = text.trim();
    if (message.length < 3 || busy) return;
    setText(""); setDraft(undefined); say({ from: "user", text: message }); setBusy(true);
    try {
      const result = await request<{ reply: string; draft: Draft | null }>("/api/chat/return-draft", { message });
      say({ from: "agent", text: result.reply });
      setDraft(result.draft ?? undefined);
    } catch (e) {
      say({ from: "agent", text: e instanceof Error ? e.message : "Demande non comprise." });
    } finally { setBusy(false); }
  }

  async function submit() {
    if (!draft || busy) return;
    if (!detourValid) { say({ from: "agent", text: "Le détour maximal doit être un nombre entier de mètres." }); return; }
    setBusy(true);
    try {
      const created = await request<{ id: string }>("/api/chat/return-submit", draft);
      setDraft(undefined);
      say({ from: "agent", text: `Demande de ${draft.client_name} enregistrée (${draft.reference}).` });
      if (!plan) {
        say({ from: "agent", text: "Aucun plan affiché : calculez un chargement, puis cherchez une tournée depuis la carte." });
        return;
      }
      say({ from: "agent", text: "J’interroge la tournée des camions…" });
      const proposal = await request<Proposal>(`/api/plans/${plan.id}/pickup-proposal`, {
        version: plan.version, return_id: created.id, max_detour_m: Number(maxDetour),
      });
      if (proposal.status === "proposed") {
        onPickupPlan(proposal.plan);
        say({ from: "agent", text: "Oui, un camion peut passer : le point est inséré et la carte affiche la nouvelle tournée, à confirmer." });
      } else {
        const alternative = proposal.alternative
          ? ` Date alternative à confirmer : ${proposal.alternative.date.split("-").reverse().join("/")}. ${proposal.alternative.detail}`
          : " Aucune autre date de passage connue : confirmation humaine nécessaire.";
        say({ from: "agent", text: `${proposal.detail} ${proposal.reasons.join(" ")}${alternative}` });
      }
    } catch (e) {
      say({ from: "agent", text: e instanceof Error ? e.message : "Envoi impossible." });
    } finally { setBusy(false); }
  }

  if (!open) return <button className="chat-launcher primary" onClick={() => setOpen(true)}>Agent tour de contrôle</button>;
  return <aside className="chat-window" aria-label="Agent tour de contrôle">
    <header><strong>Agent tour de contrôle</strong>
      <button className="text-button" aria-label="Réduire le chat" onClick={() => setOpen(false)}>×</button></header>
    <div className="chat-lines" role="log" aria-live="polite">
      {lines.map((line, index) => <p key={index} className={`chat-${line.from}`}>{line.text}</p>)}
      {draft && <div className="chat-draft">
        <strong>{draft.client_name}</strong>
        <span>{draft.place}</span>
        <span>{draft.weight_kg} kg · {draft.length_cm}×{draft.width_cm}×{draft.height_cm} cm</span>
        <label>Détour maximal accepté (m)
          <input inputMode="numeric" value={maxDetour} onChange={e => setMaxDetour(e.target.value)} /></label>
        <div><button className="primary" disabled={busy} onClick={() => void submit()}>Envoyer</button>
          <button className="secondary" disabled={busy} onClick={() => { setDraft(undefined); say({ from: "agent", text: "Demande annulée, rien n’a été créé." }); }}>Annuler</button></div>
      </div>}
      <div ref={end} />
    </div>
    <form onSubmit={e => { e.preventDefault(); void send(); }}>
      <input value={text} maxLength={600} placeholder="Ex : client Dupont, enlèvement à Montrouge, 8 kg"
        aria-label="Message à l’agent" onChange={e => setText(e.target.value)} disabled={busy} />
      <button className="primary" disabled={busy || text.trim().length < 3}>Envoyer</button>
    </form>
  </aside>;
}
