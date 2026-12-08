// Composants visuels du tableau de bord : une phrase-clé, une image lisible d'un coup d'œil, le détail sur demande.
import { useState, type ReactNode } from "react";
import { AlertTriangle, CalendarClock, CheckCircle2, ChevronRight, Clock, Hourglass, Inbox, Info } from "lucide-react";
import type { Alerte, Avancement, Decision, MarcheResume, Paiement } from "../api";
import * as F from "../lib/format";
import { personne } from "./Demande";

const VERT = "#008D36", ORANGE = "#CE651B", ROUGE = "#E94E1B";

// ------------------------------------------------------------------ statut d'un chantier
export type Statut = { cle: "ok" | "leger" | "fort" | "nd"; label: string; couleur: string; icon: ReactNode };
export function statutChantier(ecart: number | null): Statut {
  if (ecart === null) return { cle: "nd", label: "Non comparable", couleur: "var(--line-strong)", icon: <Info aria-hidden className="size-4" /> };
  if (ecart >= -5) return { cle: "ok", label: "Dans les temps", couleur: VERT, icon: <CheckCircle2 aria-hidden className="size-4" /> };
  if (ecart >= -20) return { cle: "leger", label: "Léger retard", couleur: ORANGE, icon: <Clock aria-hidden className="size-4" /> };
  return { cle: "fort", label: "Retard important", couleur: ROUGE, icon: <AlertTriangle aria-hidden className="size-4" /> };
}

function Compteur({ n, label, couleur, icon }: { n: number | string; label: string; couleur: string; icon: ReactNode }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-line bg-surface-2 px-3 py-2.5">
      <span className="grid size-8 shrink-0 place-items-center rounded-lg text-white" style={{ background: couleur }}>{icon}</span>
      <div className="min-w-0">
        <p className="text-xl leading-none font-bold tabular-nums">{n}</p>
        <p className="mt-0.5 truncate text-xs text-muted">{label}</p>
      </div>
    </div>
  );
}

const court = (id: string) => id.replace(/^AFI-/, "");

// ------------------------------------------------------------------ avancement : nuage « temps écoulé / travaux réalisés »
export function AvancementVisuel({ items, onOpen }: { items: Avancement[]; onOpen: (id: string) => void }) {
  const [survol, setSurvol] = useState<number | null>(null);
  const pts = items.filter((a) => a.avancement_pct !== null && a.temps_ecoule_pct !== null).map((a) => ({
    a, x: Number(a.temps_ecoule_pct), y: Number(a.avancement_pct), s: statutChantier(a.ecart_pct_points === null ? null : Number(a.ecart_pct_points)),
  }));
  if (!pts.length) return <p className="rounded-xl bg-surface-2 px-4 py-6 text-center text-sm text-muted">Aucun relevé d'avancement comparable.</p>;
  const nb = (k: Statut["cle"]) => pts.filter((p) => p.s.cle === k).length;
  const W = 560, H = 310, P = { l: 44, r: 18, t: 30, b: 40 };
  const xMax = Math.min(200, Math.max(100, Math.ceil(Math.max(...pts.map((p) => p.x)) / 20) * 20));
  const X = (v: number) => P.l + (Math.min(v, xMax) / xMax) * (W - P.l - P.r);
  const Y = (v: number) => H - P.b - (v / 100) * (H - P.t - P.b);
  const sel = survol === null ? null : pts[survol];
  return (
    <div className="flex flex-col gap-4 @3xl:flex-row">
      <div className="grid shrink-0 grid-cols-3 gap-2 @3xl:w-48 @3xl:grid-cols-1">
        <Compteur n={nb("ok")} label="Dans les temps" couleur={VERT} icon={<CheckCircle2 className="size-4" />} />
        <Compteur n={nb("leger")} label="Léger retard" couleur={ORANGE} icon={<Clock className="size-4" />} />
        <Compteur n={nb("fort")} label="Retard important" couleur={ROUGE} icon={<AlertTriangle className="size-4" />} />
      </div>
      <div className="relative min-w-0 flex-1">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
          aria-label={`Chantiers : ${pts.map((p) => `${p.a.id} ${F.nombre(p.y)} % réalisés pour ${F.nombre(p.x)} % du délai`).join(" ; ")}`}>
          {/* zones : au-dessus de la diagonale = en avance, en dessous = en retard */}
          <polygon points={`${X(0)},${Y(0)} ${X(100)},${Y(100)} ${X(xMax)},${Y(100)} ${X(xMax)},${Y(0)}`} fill={ROUGE} opacity="0.06" />
          <polygon points={`${X(0)},${Y(0)} ${X(0)},${Y(100)} ${X(100)},${Y(100)}`} fill={VERT} opacity="0.06" />
          {[0, 50, 100].map((v) => (
            <g key={v}>
              <line x1={P.l} x2={W - P.r} y1={Y(v)} y2={Y(v)} stroke="var(--line)" />
              <text x={P.l - 8} y={Y(v) + 4} textAnchor="end" className="fill-muted" style={{ fontSize: 11 }}>{v} %</text>
            </g>
          ))}
          {Array.from({ length: xMax / 50 + 1 }, (_, i) => i * 50).map((v) => (
            <text key={v} x={X(v)} y={H - P.b + 16} textAnchor="middle" className="fill-muted" style={{ fontSize: 11 }}>{v} %</text>
          ))}
          <line x1={X(0)} y1={Y(0)} x2={X(100)} y2={Y(100)} stroke="var(--muted)" strokeWidth="1.5" strokeDasharray="5 5" />
          <text x={X(30)} y={Y(30) - 10} textAnchor="middle" className="fill-muted" style={{ fontSize: 11 }} transform={`rotate(${-Math.atan((Y(0) - Y(100)) / (X(100) - X(0))) * 180 / Math.PI} ${X(30)} ${Y(30) - 10})`}>rythme prévu</text>
          <line x1={X(100)} x2={X(100)} y1={P.t} y2={H - P.b} stroke={ROUGE} strokeWidth="1.5" />
          <text x={X(100) + 5} y={P.t - 6} style={{ fontSize: 11, fill: ROUGE, fontWeight: 600 }}>date de fin</text>
          <text x={(P.l + W - P.r) / 2} y={H - 6} textAnchor="middle" className="fill-muted" style={{ fontSize: 11 }}>Temps écoulé sur le délai du contrat →</text>
          <text x={P.l - 8} y={14} className="fill-muted" style={{ fontSize: 11 }}>↑ Travaux réalisés</text>
          {pts.map((p, i) => (
            <g key={p.a.id} className="cursor-pointer" onMouseEnter={() => setSurvol(i)} onMouseLeave={() => setSurvol(null)}
              onFocus={() => setSurvol(i)} onBlur={() => setSurvol(null)} onClick={() => onOpen(p.a.id)} tabIndex={0} role="button"
              aria-label={`${p.a.id} : ${F.nombre(p.y)} % réalisés, ${F.nombre(p.x)} % du délai écoulé, ${p.s.label}`}>
              <circle cx={X(p.x)} cy={Y(p.y)} r="16" fill="transparent" />
              <circle cx={X(p.x)} cy={Y(p.y)} r={survol === i ? 9 : 7} fill={p.s.couleur} stroke="var(--surface)" strokeWidth="2" />
              <text x={X(p.x) + (p.x > xMax * 0.8 ? -12 : 12)} y={Y(p.y) + 4} textAnchor={p.x > xMax * 0.8 ? "end" : "start"}
                className="fill-ink" style={{ fontSize: 11, fontWeight: 600 }}>{court(p.a.id)}</text>
            </g>
          ))}
        </svg>
        {sel && (
          <div className="pointer-events-none absolute z-10 w-60 rounded-xl border border-line bg-surface p-3 text-sm shadow-lg"
            style={{ left: `${Math.min(70, (X(sel.x) / W) * 100)}%`, top: `${Math.max(0, (Y(sel.y) / H) * 100 - 38)}%` }}>
            <p className="font-semibold text-accent">{sel.a.id}</p>
            <p className="line-clamp-2 text-xs text-muted">{F.objet(sel.a.objet)}</p>
            <p className="mt-1.5"><strong>{F.nombre(sel.y)} %</strong> des travaux réalisés</p>
            <p><strong>{F.nombre(sel.x)} %</strong> du délai écoulé</p>
            <p className="mt-1 flex items-center gap-1 font-medium" style={{ color: sel.s.couleur }}>{sel.s.icon}{sel.s.label}</p>
          </div>
        )}
        <p className="mt-1 text-center text-xs text-muted">Un point sous la ligne pointillée avance moins vite que prévu. Cliquez sur un point pour ouvrir le marché.</p>
      </div>
    </div>
  );
}

export function resumeAvancement(items: Avancement[]) {
  const pts = items.filter((a) => a.ecart_pct_points !== null);
  if (!pts.length) return "Aucun chantier comparable pour l'instant.";
  const retard = pts.filter((a) => Number(a.ecart_pct_points) < -5).length;
  const pire = [...pts].sort((a, b) => Number(a.ecart_pct_points) - Number(b.ecart_pct_points))[0];
  return retard
    ? `${retard} chantier${retard > 1 ? "s" : ""} sur ${pts.length} avance${retard > 1 ? "nt" : ""} moins vite que prévu. Le plus en retard : ${pire.id}.`
    : `Les ${pts.length} chantiers suivis avancent au rythme prévu.`;
}

// ------------------------------------------------------------------ alertes : barres « jours de retard »
const CODES: Record<string, string> = { D07: "Fin des travaux" };
const libelleAlerte = (a: Alerte) => CODES[a.code] ?? a.intitule.replace(/^D\d+\s*/, "");

export function AlertesVisuel({ alertes, compte, onOpen }: { alertes: Alerte[]; compte: Record<string, number>; onOpen: (id: string) => void }) {
  const retards = alertes.filter((a) => a.jours_restants < 0).sort((a, b) => a.jours_restants - b.jours_restants).slice(0, 5);
  const bientot = alertes.filter((a) => a.jours_restants >= 0).sort((a, b) => a.jours_restants - b.jours_restants).slice(0, 4);
  const max = Math.max(1, ...retards.map((a) => -a.jours_restants));
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-2">
        <Compteur n={compte.depassement ?? 0} label="Dépassées" couleur={ROUGE} icon={<AlertTriangle className="size-4" />} />
        <Compteur n={(compte.imminente ?? 0) + (compte.echeance ?? 0)} label="Bientôt" couleur={ORANGE} icon={<Hourglass className="size-4" />} />
        <Compteur n={compte.rappel ?? 0} label="Rappels" couleur="#2C89AA" icon={<CalendarClock className="size-4" />} />
      </div>
      {!retards.length && !bientot.length && <p className="rounded-xl bg-surface-2 px-4 py-5 text-center text-sm text-muted">Aucune échéance à surveiller. 🎉</p>}
      {!!retards.length && (
        <div>
          <p className="mb-2 text-xs font-medium tracking-wide text-muted uppercase">Jours de retard</p>
          <ul className="space-y-2.5">
            {retards.map((a, i) => (
              <li key={i}>
                <button type="button" onClick={() => onOpen(a.marche_id)} className="group block w-full text-start"
                  title={`${a.marche_id} · ${libelleAlerte(a)} · échéance ${F.date(a.echeance)}`}>
                  <div className="mb-1 flex items-baseline gap-2 text-sm">
                    <span className="font-semibold text-accent group-hover:underline">{a.marche_id}</span>
                    <span className="min-w-0 flex-1 truncate text-muted">{libelleAlerte(a)}</span>
                    <span className="font-bold text-danger tabular-nums">+{-a.jours_restants} j</span>
                  </div>
                  <div className="h-2 rounded-full bg-surface-3">
                    <div className="h-full rounded-full" style={{ width: `${(-a.jours_restants / max) * 100}%`, background: ROUGE }} />
                  </div>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {!!bientot.length && (
        <div className="flex flex-wrap gap-2">
          {bientot.map((a, i) => (
            <button key={i} type="button" onClick={() => onOpen(a.marche_id)}
              className="inline-flex items-center gap-1.5 rounded-full border border-orange-brule/40 bg-orange-brule/5 px-3 py-1 text-xs hover:border-orange-brule">
              <Hourglass aria-hidden className="size-3.5 text-warn" /><strong>{a.marche_id}</strong> {libelleAlerte(a)} · J-{a.jours_restants}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function resumeAlertes(alertes: Alerte[]) {
  const retards = alertes.filter((a) => a.jours_restants < 0).sort((a, b) => a.jours_restants - b.jours_restants);
  if (!retards.length) return alertes.length ? `${alertes.length} échéance(s) à venir, aucune dépassée.` : "Aucune échéance à surveiller.";
  const p = retards[0];
  return `${retards.length} échéance${retards.length > 1 ? "s" : ""} dépassée${retards.length > 1 ? "s" : ""}. La plus ancienne : ${p.marche_id}, ${libelleAlerte(p).toLowerCase()} dépassée de ${-p.jours_restants} jours.`;
}

// ------------------------------------------------------------------ paiements : parcours « à mandater → à payer → payé »
const GROUPES = [
  { cle: "mandater", label: "À mandater", aide: "facture constatée, ordre de paiement à émettre", couleur: "#2C89AA",
    etapes: ["terme_ou_demande", "livraison", "constatation", "motifs_notifies", "regularisation"] },
  { cle: "payer", label: "À payer", aide: "mandaté, virement à effectuer", couleur: ORANGE, etapes: ["mandatement", "ordre_paiement_recu"] },
  { cle: "paye", label: "Payés", aide: "paiement effectué", couleur: VERT, etapes: ["paiement"] },
];

export function PaiementsVisuel({ paiements, onOpen }: { paiements: Paiement[]; onOpen: (id: string) => void }) {
  if (!paiements.length) return <p className="rounded-xl bg-surface-2 px-4 py-6 text-center text-sm text-muted">Aucun décompte enregistré.</p>;
  const delais = paiements.map((p) => p.jours_constatation_mandatement).filter((x): x is number => x !== null);
  const moyen = delais.length ? delais.reduce((s, x) => s + x, 0) / delais.length : null;
  const attente = paiements.filter((p) => p.en_attente_depuis !== null).sort((a, b) => (b.en_attente_depuis ?? 0) - (a.en_attente_depuis ?? 0))[0];
  return (
    <div className="space-y-4">
      <div className="flex items-stretch gap-1.5">
        {GROUPES.map((g, i) => {
          const l = paiements.filter((p) => g.etapes.includes(p.etape));
          const somme = l.reduce((s, p) => s + Number(p.montant || 0), 0);
          return (
            <div key={g.cle} className="flex flex-1 items-center gap-1.5">
              <div className="flex-1 rounded-xl border border-line bg-surface-2 p-3" style={{ borderTop: `4px solid ${g.couleur}` }} title={g.aide}>
                <p className="text-xs font-medium text-muted">{g.label}</p>
                <p className="text-2xl font-bold tabular-nums">{l.length}</p>
                <p className="text-xs text-muted tabular-nums">{F.montantCourt(somme)}</p>
              </div>
              {i < GROUPES.length - 1 && <ChevronRight aria-hidden className="size-4 shrink-0 text-muted" />}
            </div>
          );
        })}
      </div>
      <div className="grid gap-2 @lg:grid-cols-2">
        {moyen !== null && <div className="rounded-xl bg-surface-2 px-3 py-2.5 text-sm">
          <p className="text-xs text-muted">Délai moyen entre facture constatée et ordre de paiement</p>
          <p className="text-lg font-bold">{F.nombre(moyen, 0)} jours</p>
        </div>}
        {attente && <button type="button" onClick={() => onOpen(attente.marche_id)} className="rounded-xl border border-orange-brule/40 bg-orange-brule/5 px-3 py-2.5 text-start text-sm hover:border-orange-brule">
          <p className="text-xs text-muted">Attend le plus longtemps</p>
          <p className="font-semibold">{attente.decompte} · <span className="text-accent">{attente.marche_id}</span> · <span className="text-warn">{attente.en_attente_depuis} j</span></p>
        </button>}
      </div>
    </div>
  );
}

export function resumePaiements(paiements: Paiement[]) {
  const nonPayes = paiements.filter((p) => p.etape !== "paiement");
  if (!paiements.length) return "Aucune facture enregistrée.";
  const somme = nonPayes.reduce((s, p) => s + Number(p.montant || 0), 0);
  return nonPayes.length ? `${nonPayes.length} facture${nonPayes.length > 1 ? "s" : ""} en cours de traitement, pour ${F.montantCourt(somme)}.` : "Toutes les factures enregistrées sont payées.";
}

// ------------------------------------------------------------------ décisions : ce qui vous attend
/** Libellé lisible d'une décision : une demande de validation devient « Relevé à approuver… (Direction technique) ». */
const ACTIONS: Record<string, string> = {
  record_physical_progress: "un nouveau relevé d'avancement", track_payments: "une étape de paiement", apply_suspension: "une prolongation de délai",
  update_market: "une modification de marché", log_event: "un événement de marché", record_decision: "une décision", import_file: "un import de fichier",
  confirm_completeness: "un constat de dossier complet",
};
export function objetDecision(d: Decision): string {
  const m = /^(\w+) demandé par (\S+)$/.exec(d.objet);
  if (d.type !== "validation_N2" || !m) return d.objet;
  return `Approuver ${ACTIONS[m[1]] ?? m[1].replace(/_/g, " ")} (demandé par ${personne(m[2])})`;
}

export function DecisionsVisuel({ decisions, onOpen }: { decisions: Decision[]; onOpen: (id: string) => void }) {
  const aVous = decisions.filter((d) => d.pour === "action");
  const info = decisions.length - aVous.length;
  if (!decisions.length) return <p className="rounded-xl bg-surface-2 px-4 py-6 text-center text-sm text-muted">Rien en attente. 🎉</p>;
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2">
        <Compteur n={aVous.length} label="À traiter par vous" couleur={ORANGE} icon={<Inbox className="size-4" />} />
        <Compteur n={info} label="Pour information" couleur="#2C89AA" icon={<Info className="size-4" />} />
      </div>
      {aVous.slice(0, 3).map((d) => (
        <div key={`${d.type}-${d.id}`} className="flex items-start gap-3 rounded-xl border border-orange/30 bg-orange/5 px-3 py-2.5">
          <span aria-hidden className="mt-1.5 size-2 shrink-0 rounded-full bg-orange" />
          <div className="min-w-0 flex-1">
            <p className="line-clamp-2 text-sm" dir="auto">{objetDecision(d)}</p>
            {d.type === "validation_N2" && <a href="#/validations" className="mt-0.5 me-3 text-xs font-semibold text-accent hover:underline">Ouvrir dans Validations</a>}
            {d.marche_id && <button type="button" onClick={() => onOpen(d.marche_id!)} className="mt-0.5 text-xs font-semibold text-accent hover:underline">{d.marche_id}</button>}
          </div>
        </div>
      ))}
      {aVous.length > 3 && <p className="text-xs text-muted">+ {aVous.length - 3} autre(s) dans le détail.</p>}
    </div>
  );
}

// ------------------------------------------------------------------ passation : où en sont les appels d'offres
const ETAPES_PASSATION = ["programmation", "preparation", "publication", "ouverture", "evaluation"];

export function PassationVisuel({ marches, onOpen }: { marches: MarcheResume[]; onOpen: (id: string) => void }) {
  const liste = marches.filter((m) => ETAPES_PASSATION.includes(m.phase ?? ""));
  const auj = new Date(); auj.setHours(0, 0, 0, 0);
  const prochaine = liste.filter((m) => m.date_limite_offres && new Date(`${m.date_limite_offres}T00:00:00`) >= auj)
    .sort((a, b) => (a.date_limite_offres! < b.date_limite_offres! ? -1 : 1))[0];
  const jours = prochaine ? Math.round((new Date(`${prochaine.date_limite_offres}T00:00:00`).getTime() - auj.getTime()) / 86400000) : null;
  return (
    <div className="space-y-4">
      <ol className="flex items-start">
        {ETAPES_PASSATION.map((p, i) => {
          const n = liste.filter((m) => m.phase === p).length;
          return (
            <li key={p} className="relative flex flex-1 flex-col items-center text-center">
              {i > 0 && <span aria-hidden className="absolute top-5 right-1/2 h-0.5 w-full bg-line" />}
              <span className={`relative z-10 grid size-10 place-items-center rounded-full text-sm font-bold ${n ? "text-white" : "bg-surface-3 text-muted"}`}
                style={n ? { background: F.phase(p).couleur } : undefined}>{n}</span>
              <span className="mt-1.5 text-[11px] leading-tight text-muted @lg:text-xs">{F.phase(p).label}</span>
            </li>
          );
        })}
      </ol>
      {prochaine && (
        <button type="button" onClick={() => onOpen(prochaine.id)} className="flex w-full items-center gap-3 rounded-xl border border-accent/30 bg-accent-soft px-3 py-2.5 text-start hover:border-accent">
          <CalendarClock aria-hidden className="size-5 shrink-0 text-accent" />
          <div className="min-w-0 flex-1 text-sm">
            <p className="text-xs text-muted">Prochaine date limite de dépôt des offres</p>
            <p className="truncate"><strong className="text-accent">{prochaine.id}</strong> · {F.objet(prochaine.objet)}</p>
          </div>
          <span className="shrink-0 text-lg font-bold text-accent">J-{jours}</span>
        </button>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ marchés : tuiles
export function MarchesTuiles({ marches, onOpen, limite = 6 }: { marches: MarcheResume[]; onOpen: (id: string) => void; limite?: number }) {
  const liste = [...marches].sort((a, b) => Number(b.montant_ttc) - Number(a.montant_ttc)).slice(0, limite);
  if (!liste.length) return <p className="rounded-xl bg-surface-2 px-4 py-6 text-center text-sm text-muted">Aucun marché.</p>;
  return (
    <div className="grid gap-3 @lg:grid-cols-2 @4xl:grid-cols-3">
      {liste.map((m) => (
        <button key={m.id} type="button" onClick={() => onOpen(m.id)}
          className="group flex flex-col rounded-xl border border-line bg-surface-2 p-3.5 text-start transition hover:-translate-y-0.5 hover:border-accent hover:shadow-md">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-accent">{m.id}</span>
            <span className="ms-auto inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium text-white" style={{ background: F.phase(m.phase).couleur }}>{F.phase(m.phase).label}</span>
          </div>
          <p className="mt-1.5 line-clamp-2 flex-1 text-sm">{F.objet(m.objet)}</p>
          <p className="mt-2 text-lg font-bold tabular-nums">{F.montantCourt(m.montant_ttc)}</p>
        </button>
      ))}
    </div>
  );
}
