import React, { useCallback, useEffect, useState } from "react";
import { Check, Clock, History, Inbox, RefreshCw, Send, X } from "lucide-react";
import { api, type Me, type Validation, type ValidationInboxItem, type ValidationResult } from "../api";
import { ValidationDecisionControls } from "./ValidationDecisionControls";
import { decrire, personne, ResumeDemande } from "./Demande";

const quand = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("fr-FR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "";

function Statut({ statut }: { statut: string }) {
  const s = {
    en_attente: { t: "En attente", c: "border-orange-brule/60 text-warn", i: <Clock aria-hidden className="size-3.5" /> },
    executee: { t: "Approuvée", c: "border-ok/50 text-ok", i: <Check aria-hidden className="size-3.5" /> },
    approuvee: { t: "Approuvée", c: "border-ok/50 text-ok", i: <Check aria-hidden className="size-3.5" /> },
    rejetee: { t: "Refusée", c: "border-danger/50 text-danger", i: <X aria-hidden className="size-3.5" /> },
  }[statut] ?? { t: statut, c: "border-line text-muted", i: null };
  return <span className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${s.c}`}>{s.i}{s.t}</span>;
}

function Entete({ item, statut }: { item: ValidationInboxItem; statut: string }) {
  const d = decrire(item.outil, item.apercu);
  return (
    <>
      <div className="flex flex-wrap items-start gap-2">
        <h3 className="min-w-0 flex-1 font-semibold">{d.titre}</h3>
        <Statut statut={statut} />
      </div>
      <p className="mt-1 text-sm text-muted">
        Demandé par <span className="font-medium text-ink">{personne(item.demande_par)}</span>
        {item.created_at && <> · {quand(item.created_at)}</>}
        {d.marche && <> · marché <a href={`#/marches/${d.marche}`} className="font-medium text-accent hover:underline">{d.marche}</a></>}
      </p>
    </>
  );
}

function Decision({ item }: { item: ValidationInboxItem }) {
  if (item.statut === "en_attente") return <p className="mt-2 text-sm text-warn">En attente d'une autre personne habilitée.</p>;
  return (
    <div className={`mt-3 rounded-lg border-s-4 p-3 text-sm ${item.statut === "rejetee" ? "border-danger bg-danger/5" : "border-ok bg-ok/5"}`}>
      <p><span className="font-medium">{item.statut === "rejetee" ? "Refusée" : "Approuvée"}</span>
        {item.decide_par && <> par {personne(item.decide_par)}</>}{item.decided_at && <> · {quand(item.decided_at)}</>}</p>
      {item.motif && <p className="mt-1"><span className="text-muted">Motif :</span> {item.motif}</p>}
      <p className="mt-1 text-muted">{item.statut === "rejetee" ? "Aucune donnée n'a été modifiée." : "La donnée a été enregistrée."}</p>
    </div>
  );
}

type Onglet = "a_valider" | "historique" | "mes_demandes";

export function ValidationInbox({ me, onValidationResult }: {
  me: Me;
  onValidationResult?: (validation: Validation, result: ValidationResult) => void;
}) {
  const [items, setItems] = useState<ValidationInboxItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [annonce, setAnnonce] = useState<{ ok: boolean; texte: string } | null>(null);
  const [onglet, setOnglet] = useState<Onglet>("a_valider");

  const refresh = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      setItems(await api<ValidationInboxItem[]>("/api/validations"));
    } catch (e) {
      setItems([]);
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const onResult = (item: ValidationInboxItem, result: ValidationResult) => {
    const validation: Validation = { validation_id: item.validation_id, outil: item.outil, apercu: item.apercu,
      demande_par: item.demande_par, statut: result.statut };
    const titre = decrire(item.outil, item.apercu).titre;
    const ok = result.statut === "executee" || result.statut === "rejetee";
    setAnnonce({ ok, texte: result.statut === "executee" ? `Approuvée : ${titre}. La donnée est enregistrée.`
      : result.statut === "rejetee" ? `Refusée : ${titre}. Rien n'a été modifié.`
        : `${titre} : ${result.message || "l'action n'a pas pu être exécutée."}` });
    onValidationResult?.(validation, result);
    void refresh();
  };

  const aValider = items.filter((i) => i.statut === "en_attente" && i.peut_valider);
  const historique = items.filter((i) => i.decide_par === me.id && i.statut !== "en_attente");
  const mesDemandes = items.filter((i) => i.demande_par === me.id);
  const onglets: { id: Onglet; label: string; n: number; icon: React.ReactNode }[] = [
    { id: "a_valider", label: "À valider", n: aValider.length, icon: <Inbox aria-hidden className="size-4" /> },
    { id: "historique", label: "Mes décisions", n: historique.length, icon: <History aria-hidden className="size-4" /> },
    { id: "mes_demandes", label: "Mes demandes", n: mesDemandes.length, icon: <Send aria-hidden className="size-4" /> },
  ];
  const vide = { a_valider: "Rien à valider pour le moment.", historique: "Vous n'avez encore approuvé ou refusé aucune demande.",
    mes_demandes: "Vous n'avez fait aucune demande." }[onglet];
  const liste = { a_valider: aValider, historique, mes_demandes: mesDemandes }[onglet];

  return (
    <div className="space-y-4">
      <p className="max-w-2xl text-sm text-muted">Toute action qui modifie une donnée (relevé de chantier, étape de paiement, prolongation…)
        attend l'accord d'une <strong>autre</strong> personne habilitée. Vous ne pouvez pas approuver vos propres demandes.</p>
      <div className="flex flex-wrap items-center gap-2">
        <div role="tablist" className="inline-flex rounded-xl border border-line bg-surface p-1">
          {onglets.map((o) => (
            <button key={o.id} role="tab" aria-selected={onglet === o.id} onClick={() => setOnglet(o.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${onglet === o.id ? "bg-accent text-accent-ink" : "text-muted hover:text-ink"}`}>
              {o.icon}{o.label}
              <span className={`rounded-full px-1.5 text-xs ${onglet === o.id ? "bg-white/25" : "bg-surface-3"}`}>{o.n}</span>
            </button>
          ))}
        </div>
        <button type="button" onClick={() => void refresh()} disabled={loading} aria-label="Actualiser"
          className="ms-auto inline-flex items-center gap-1.5 rounded-lg border border-line-strong px-3 py-1.5 text-sm hover:bg-surface-3 disabled:opacity-50">
          <RefreshCw aria-hidden className={`size-4 ${loading ? "animate-spin" : ""}`} /> Actualiser
        </button>
      </div>
      {error && <p role="alert" className="rounded-lg border border-danger/50 bg-surface p-3 text-sm text-danger">{error}</p>}
      {annonce && <p role="status" className={`flex items-center gap-2 rounded-lg border p-3 text-sm ${annonce.ok ? "border-ok/40 bg-ok/5" : "border-danger/40 bg-danger/5"}`}>
        {annonce.ok ? <Check aria-hidden className="size-4 text-ok" /> : <X aria-hidden className="size-4 text-danger" />}{annonce.texte}</p>}
      {!loading && !error && !liste.length && <p className="rounded-xl border border-dashed border-line-strong p-6 text-center text-sm text-muted">{vide}</p>}
      <div className="space-y-3">
        {liste.map((item) => (
          <article key={item.validation_id} className="rounded-xl border border-line bg-surface p-4">
            <Entete item={item} statut={item.statut} />
            <ResumeDemande outil={item.outil} apercu={item.apercu} effet={onglet === "a_valider"} />
            {onglet === "a_valider"
              ? <ValidationDecisionControls validationId={item.validation_id} onResult={(r) => onResult(item, r)} />
              : <Decision item={item} />}
          </article>
        ))}
      </div>
    </div>
  );
}
