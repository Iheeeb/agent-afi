import { useEffect, useState, type ReactNode } from "react";
import { decrire, ResumeDemande } from "./Demande";
import { motion } from "framer-motion";
import { AlertTriangle, BookOpen, Check, ChevronDown, Copy, Download, Info, ShieldAlert, ShieldCheck, X } from "lucide-react";
import { type Me, type Reponse, type Source, type Validation, type ValidationResult } from "../api";
import { Markdown } from "../markdown";
import { ValidationDecisionControls } from "./ValidationDecisionControls";
import { ProgressEvolution } from "./ProgressEvolution";

export const ETIQUETTES: Record<string, { label: string; cls: string }> = {
  legale: { label: "Base légale", cls: "border-bleu text-bleu-fonce dark:text-bleu-clair" },
  contractuelle: { label: "Contractuel", cls: "border-vert text-ok" },
  interne: { label: "Interne AFI", cls: "border-bleu-moyen text-muted" },
  recommandation: { label: "Recommandation de l'agent", cls: "border-orange-brule text-warn" },
};

export function Etiquette({ k }: { k: string }) {
  const e = ETIQUETTES[k] ?? { label: k, cls: "border-line text-muted" };
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${e.cls}`}>{e.label}</span>;
}

function Section({ title, children, open = false }: { title: string; children: ReactNode; open?: boolean }) {
  return (
    <details open={open} className="group mt-2 rounded-lg border border-line bg-surface-2">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm font-medium text-ink select-none">
        <ChevronDown aria-hidden className="size-4 text-muted transition-transform group-open:rotate-180" />{title}
      </summary>
      <div className="border-t border-line px-3 py-2 text-sm">{children}</div>
    </details>
  );
}

function SourceItem({ s }: { s: Source }) {
  const url = /^https?:\/\//.test(s.lien || "");
  return (
    <li className="py-1">
      <span className="font-medium"><bdi dir="auto">{s.texte}</bdi></span>, art. <bdi dir="ltr">{s.article}</bdi> ·
      {" "}version : <bdi dir="ltr">{s.version}</bdi>{s.page ? <> · p. <bdi dir="ltr">{s.page}</bdi></> : null} ·{" "}
      {url ? <a dir="ltr" className="text-accent underline underline-offset-2" href={s.lien} target="_blank" rel="noopener noreferrer">lien</a>
        : <span className="text-muted">lien : <bdi dir="auto">{s.lien}</bdi></span>}
    </li>
  );
}

const Projet = () => (
  <span className="inline-flex items-center rounded border border-dashed border-orange-brule px-1.5 py-0.5 text-xs font-medium text-warn">Projet à valider</span>
);

// Liens des brouillons générés : toute URL /api/fichiers/generes/<id> présente dans la réponse.
function liensBrouillons(r: Reponse): string[] {
  return [...new Set(JSON.stringify(r).match(/\/api\/fichiers\/generes\/\d+/g) ?? [])];
}

function ValidationCard({ v, me, onResult }: {
  v: Validation; me: Me | null; onResult?: (validation: Validation, result: ValidationResult) => void;
}) {
  const [statut, setStatut] = useState(v.statut || "en_attente");
  const [controle, setControle] = useState<any>(null);
  const [resultMessage, setResultMessage] = useState("");
  const roles = v.roles_validateurs || [];
  const mine = !!me && v.demande_par === me.id; // séparation des tâches : jamais juge de sa propre demande
  const can = !mine && !!me && me.roles.some((r) => roles.includes(r));
  const onDecisionResult = (r: ValidationResult & { controle?: any }) => {
    v.statut = r.statut;
    setStatut(r.statut);
    setResultMessage(r.message || "");
    setControle(r.controle ?? null);
    onResult?.(v, r);
  };
  return (
    <div role="group" aria-label={`Validation requise : ${decrire(v.outil, v.apercu).titre}`} className="mt-3 rounded-xl border border-orange-brule/60 bg-surface p-3">
      <div className="flex flex-wrap items-center gap-2">
        <ShieldAlert aria-hidden className="size-4 text-warn" />
        <h3 className="text-sm font-semibold">Validation requise · {decrire(v.outil, v.apercu).titre}</h3>
        {statut === "en_attente" && <Projet />}
      </div>
      <p dir="auto" className="mt-1 text-sm">{v.message}</p>
      <ResumeDemande outil={v.outil} apercu={v.apercu} effet={statut === "en_attente"} />
      {statut === "en_attente" ? (
        <>
          <p role="status" className="mt-2 text-sm font-semibold text-warn">En attente de validation</p>
          {can ? (
            <ValidationDecisionControls validationId={v.validation_id} onResult={onDecisionResult} />
          ) : (
            <p className="mt-1 text-sm text-muted">
              {mine ? "Votre demande attend la validation d'une autre personne habilitée (séparation des tâches)"
                : "Votre rôle ne permet pas de valider : une personne habilitée doit le faire"}. Elle la retrouvera dans « Validations ».
            </p>
          )}
        </>
      ) : (
        <p role="status" className="mt-2 flex items-center gap-1.5 text-sm font-medium">
          {statut === "rejetee" ? <><X aria-hidden className="size-4 text-danger" /> Rejetée : aucune donnée n'a été créée.</>
            : statut === "executee" ? <><Check aria-hidden className="size-4 text-ok" /> Approuvée et exécutée.</>
              : <><X aria-hidden className="size-4 text-danger" /> Approbation enregistrée, mais exécution non réalisée ({statut}).</>}
        </p>
      )}
      {resultMessage && <p dir="auto" className={`mt-1 text-sm ${statut === "executee" || statut === "rejetee" ? "text-muted" : "text-danger"}`}>{resultMessage}</p>}
      {controle && (
        <div className="mt-2 text-sm">
          <strong>Contrôle du dossier</strong> : {controle.donnees?.resultat ?? controle.statut}
          <ul className="list-disc ps-5">{(controle.donnees?.anomalies || []).map((a: any, i: number) =>
            <li key={i} dir="auto">{a.libelle || a.message || a.code || "élément sans libellé"}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

export function Attente() {
  const [s, setS] = useState(0);
  useEffect(() => {
    const t0 = Date.now();
    const iv = setInterval(() => setS(Math.round((Date.now() - t0) / 1000)), 1000);
    return () => clearInterval(iv);
  }, []);
  return (
    <div role="status" aria-live="polite" className="max-w-xl space-y-2 rounded-2xl border border-line bg-surface p-4">
      <div className="h-3 w-3/4 animate-pulse rounded bg-surface-3" />
      <div className="h-3 w-1/2 animate-pulse rounded bg-surface-3" />
      <p className="text-xs text-muted">L'agent analyse… {s} s</p>
    </div>
  );
}

export function BotMessage({ r, me, onValidationResult }: {
  r: Reponse; me: Me | null; onValidationResult?: (validation: Validation, result: ValidationResult) => void;
}) {
  const [details, setDetails] = useState(false);
  const [copied, setCopied] = useState(false);
  if (r.erreur) return <div role="alert" className="max-w-2xl rounded-2xl border border-danger/50 bg-surface p-4 text-sm text-danger">Erreur : {r.erreur}</div>;
  const secours = !!r.chemin && r.chemin !== "llm" && r.chemin !== "deterministe";
  const liens = liensBrouillons(r);
  const copier = async () => {
    try { await navigator.clipboard.writeText(r.reponse || ""); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* refusé */ }
  };
  return (
    <motion.article initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, ease: [0.2, 0.8, 0.2, 1] }}
      className={`max-w-3xl rounded-2xl border bg-surface p-4 ${secours ? "border-orange-brule/70" : "border-line"}`}>
      <div className="mb-1 flex flex-wrap items-center gap-2">
        {r.etiquette && !r.hors_sujet && <Etiquette k={r.etiquette} />}
        {secours && <span className="rounded-full border border-orange-brule px-2 py-0.5 text-xs text-warn" title={r.chemin}>mode secours</span>}
        <div className="ms-auto flex items-center gap-1">
          {(r.agent || r.langue || r.duree_ms != null) && (
            <button onClick={() => setDetails(!details)} aria-expanded={details}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-muted hover:bg-surface-3">
              <Info aria-hidden className="size-3.5" /> Détails
            </button>
          )}
          <button aria-label="Copier la réponse" onClick={copier} className="rounded-md p-1.5 text-muted hover:bg-surface-3">
            {copied ? <Check aria-hidden className="size-3.5" /> : <Copy aria-hidden className="size-3.5" />}
          </button>
        </div>
      </div>
      {details && (
        <dl className="mb-2 flex flex-wrap gap-x-4 gap-y-1 rounded-lg bg-surface-2 px-3 py-2 text-xs text-muted">
          {r.agent && <div><dt className="inline">Agent : </dt><dd className="inline font-medium text-ink">{r.agent}</dd></div>}
          {r.langue && <div><dt className="inline">Langue : </dt><dd className="inline font-medium text-ink">{r.langue}</dd></div>}
          {r.duree_ms != null && <div><dt className="inline">Temps : </dt><dd className="inline font-medium text-ink">{(r.duree_ms / 1000).toFixed(1)} s</dd></div>}
          {r.chemin && <div><dt className="inline">Chemin : </dt><dd className="inline font-medium text-ink">{r.chemin}</dd></div>}
        </dl>
      )}
      <Markdown src={r.reponse || ""} />
      {r.suivi_physique && <ProgressEvolution data={r.suivi_physique} />}
      {!!r.informations_manquantes?.length && (
        <div className="mt-2 rounded-lg border-s-4 border-bleu-moyen bg-surface-2 px-3 py-2 text-sm"><strong>Informations manquantes</strong>
          <ul className="list-disc ps-5">{r.informations_manquantes.map((x, i) => <li key={i} dir="auto">{x}</li>)}</ul></div>
      )}
      {r.refus_n3 && (
        <div className="mt-3 rounded-xl border border-danger/50 p-3 text-sm">
          <h3 className="flex items-center gap-1.5 font-semibold text-danger"><ShieldCheck aria-hidden className="size-4" /> Action réservée (N3) : refusée · {r.refus_n3.libelle}</h3>
          <p className="mt-1"><strong>Préparation proposée :</strong> <bdi dir="auto">{r.refus_n3.preparation_proposee}</bdi></p>
          <div className="mt-1"><Projet /></div>
        </div>
      )}
      {(r.validations || []).map((v) => (
        <ValidationCard key={v.validation_id} v={v} me={me} onResult={onValidationResult} />
      ))}
      {!!liens.length && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {liens.map((u) => (
            <a key={u} href={u} className="inline-flex items-center gap-1.5 rounded-lg border border-line-strong px-3 py-1.5 text-sm font-medium text-accent hover:bg-surface-3">
              <Download aria-hidden className="size-4" /> Télécharger le brouillon
            </a>
          ))}
          <Projet />
        </div>
      )}
      {!!r.calculs?.length && (
        <Section title="Calculs pas à pas" open>
          {r.calculs.map((c, i) => {
            const etapes: unknown[] = Array.isArray(c) ? c : c.etapes || [typeof c === "string" ? c : JSON.stringify(c)];
            return (
              <div key={i}>{c.titre && <strong>{c.titre}</strong>}
                <ol className="list-decimal ps-5">{etapes.map((e, k) => <li key={k} dir="auto">{String(e)}</li>)}</ol>
                {c.resultat && <p>Résultat : <strong>{c.resultat}</strong></p>}</div>
            );
          })}
        </Section>
      )}
      {!!r.elements?.length && (
        <Section title="Détail étiqueté">
          {r.elements.map((e, i) => (
            <div key={i} className="py-1"><Etiquette k={e.etiquette} /> <span dir="auto">{e.texte}</span>
              {!!e.sources?.length &&               <ul className="text-muted">{e.sources.map((s, k) => <SourceItem key={k} s={s} />)}</ul>}</div>
          ))}
        </Section>
      )}
      {!!r.sources?.length && (
        <Section title={`Sources (${r.sources.length})`}>
          <ul className="divide-y divide-line">{r.sources.map((s, i) => <SourceItem key={i} s={s} />)}</ul>
        </Section>
      )}
      {!!r.avertissements?.length && (
        <div className="mt-2 flex gap-2 rounded-lg border-s-4 border-orange-brule bg-surface-2 px-3 py-2 text-sm">
          <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0 text-warn" />
          <ul>{r.avertissements.map((x, i) => <li key={i} dir="auto">{x}</li>)}</ul>
        </div>
      )}
      {!!r.outils?.length && (
        <Section title="Outils appelés">
          <ul>{r.outils.map((o, i) => <li key={i}><code dir="ltr">{o.outil}</code> (<bdi dir="auto">{o.agent}</bdi>) : {o.statut}{o.audit_id ? <> · journal #<bdi dir="ltr">{o.audit_id}</bdi></> : ""}</li>)}</ul>
        </Section>
      )}
      {!r.hors_sujet && r.reponse && (
        <p className="mt-3 flex items-center gap-1.5 text-xs text-muted">
          <BookOpen aria-hidden className="size-3.5" /> Projet à valider : l'agent prépare, une personne habilitée décide.
        </p>
      )}
    </motion.article>
  );
}
