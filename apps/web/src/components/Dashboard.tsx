// Tableau de bord selon le rôle : chaque bloc a son bouton « Demander à Dali » (explication calculée par le code).
import { useState, type ReactNode } from "react";
import { motion } from "framer-motion";
import {
  Activity, AlarmClock, ArrowRight, CalendarClock, ClipboardCheck, FileSearch, FolderKanban, Gavel, HardHat, ListChecks,
  ChevronDown, PieChart, Receipt, RefreshCw, Sparkles, Timer, TriangleAlert, Wallet,
} from "lucide-react";
import type { Alerte, Avancement, Carte, Decision, MarcheResume, Paiement, Tableau } from "../api";
import { DaliAvatar } from "./Dali";
import { BarreAvancement, Donut } from "./Charts";
import * as F from "../lib/format";
import * as V from "./Visuels";

const ICONES: Record<string, ReactNode> = {
  marches: <FolderKanban />, montant: <Wallet />, K05: <AlarmClock />, K06: <Gavel />, K07: <Timer />, K08: <ClipboardCheck />,
  execution: <HardHat />, avancement_moyen: <Activity />, passation: <FileSearch />, evaluation: <ListChecks />, decomptes_en_cours: <Receipt />,
};

export function valeurCarte(c: Carte) {
  const v = c.valeur;
  if (v === null || v === undefined) return "—";
  if (typeof v === "object") return F.nombre(Object.values(v).reduce((s: number, x) => s + Number(x || 0), 0), 0);
  if (/DT/.test(c.unite)) return F.montantCourt(v);
  if (c.unite === "%") return `${F.nombre(v)} %`;
  if (/jours/.test(c.unite)) return `${F.nombre(v)} j`;
  return F.nombre(v, 0);
}

export function DemanderDali({ question, onAsk, label = "Demander à Dali", compact = false }: {
  question: string; onAsk: (q: string) => void; label?: string; compact?: boolean;
}) {
  return (
    <button type="button" onClick={() => onAsk(question)} title={question}
      className={`group inline-flex items-center gap-2 rounded-full border border-accent/30 bg-accent-soft font-medium text-bleu-fonce transition-colors hover:border-accent hover:bg-accent hover:text-accent-ink dark:text-accent dark:hover:text-accent-ink ${compact ? "px-2 py-1 text-xs" : "py-1 ps-1 pe-3.5 text-sm"}`}>
      {compact ? <Sparkles aria-hidden className="size-3.5" /> : <DaliAvatar size={26} />}
      {label}
    </button>
  );
}

function Bloc({ titre, resume, icon, question, onAsk, children, detail, action, className = "" }: {
  titre: string; resume?: ReactNode; icon: ReactNode; question: string; onAsk: (q: string) => void; children: ReactNode;
  detail?: ReactNode; action?: ReactNode; className?: string;
}) {
  const [ouvert, setOuvert] = useState(false);
  return (
    <motion.section initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: [0.2, 0.8, 0.2, 1] }}
      className={`@container flex flex-col rounded-2xl border border-line bg-surface shadow-sm ${className}`}>
      <header className="flex items-center gap-3 px-5 pt-4">
        <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent [&>svg]:size-[18px]">{icon}</span>
        <h2 className="min-w-0 flex-1 text-[15px] font-semibold text-ink">{titre}</h2>
        {action}
        <DemanderDali question={question} onAsk={onAsk} label="Expliquer" />
      </header>
      {resume && <p className="px-5 pt-2 text-sm text-ink/80">{resume}</p>}
      <div className="flex-1 px-5 py-4">{children}</div>
      {detail && (
        <div className="border-t border-line">
          <button type="button" onClick={() => setOuvert(!ouvert)} aria-expanded={ouvert}
            className="flex w-full items-center justify-center gap-1 px-5 py-2.5 text-sm font-medium text-accent hover:bg-surface-2">
            {ouvert ? "Masquer le détail" : "Voir le détail"}
            <ChevronDown aria-hidden className={`size-4 transition-transform ${ouvert ? "rotate-180" : ""}`} />
          </button>
          {ouvert && <div className="px-5 pb-4">{detail}</div>}
        </div>
      )}
    </motion.section>
  );
}

function Vide({ children }: { children: ReactNode }) {
  return <p className="rounded-xl bg-surface-2 px-4 py-6 text-center text-sm text-muted">{children}</p>;
}

function LienMarche({ id, onOpen }: { id: string; onOpen: (id: string) => void }) {
  return <button type="button" onClick={() => onOpen(id)} className="font-semibold text-accent hover:underline" dir="ltr">{id}</button>;
}

// Cartes « chiffres clés » : un nombre, ce qu'il signifie, et l'accès à l'explication.
const ALERTE = new Set(["K05", "K06"]);
function Cartes({ cartes, onAsk }: { cartes: Carte[]; onAsk: (q: string) => void }) {
  return (
    <div className="grid grid-cols-2 gap-3 @3xl:grid-cols-4">
      {cartes.map((c, i) => {
        const alerte = ALERTE.has(c.code) && Number(typeof c.valeur === "object" ? 0 : c.valeur) > 0;
        return (
          <motion.button type="button" key={c.code} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 * i }}
            onClick={() => onAsk(c.question)} title={`Demander à Dali : ${c.question}`}
            className={`group relative flex flex-col rounded-2xl border bg-surface p-4 text-start shadow-sm transition hover:-translate-y-0.5 hover:shadow-md ${alerte ? "border-[#E94E1B]/40" : "border-line"}`}>
            <span aria-hidden className={`absolute end-4 top-4 grid size-9 place-items-center rounded-xl [&>svg]:size-[18px] ${alerte ? "bg-[#E94E1B]/10 text-danger" : "bg-accent-soft text-accent"}`}>
              {ICONES[c.code] ?? <PieChart />}</span>
            <p className={`pe-10 text-3xl font-bold tracking-tight whitespace-nowrap tabular-nums ${alerte ? "text-danger" : "text-ink"}`}>{valeurCarte(c)}</p>
            <p className="mt-0.5 line-clamp-2 text-sm text-muted">{c.libelle}</p>
            <span className="mt-2 inline-flex w-fit items-center gap-1 text-[11px] font-medium text-accent opacity-0 transition group-hover:opacity-100 group-focus-visible:opacity-100">
              <Sparkles aria-hidden className="size-3" /> Expliquer</span>
          </motion.button>
        );
      })}
    </div>
  );
}

function Phases({ indicateurs }: { indicateurs: any[] }) {
  const k1 = indicateurs.find((k) => k.code === "K01")?.valeur ?? {};
  const k2 = indicateurs.find((k) => k.code === "K02")?.valeur ?? {};
  const ordre = Object.keys(F.PHASES).filter((p) => p in k1).concat(Object.keys(k1).filter((p) => !(p in F.PHASES)));
  const data = ordre.map((p) => ({ label: F.phase(p).label, value: Number(k1[p] || 0), color: F.phase(p).couleur, montant: k2[p] }));
  if (!data.length) return <Vide>Aucun marché dans votre périmètre.</Vide>;
  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row">
      <Donut data={data} libelle="marchés" />
      <ul className="w-full flex-1 space-y-1.5 text-sm">
        {data.map((d) => (
          <li key={d.label} className="flex items-center gap-2">
            <span aria-hidden className="size-2.5 shrink-0 rounded-full" style={{ background: d.color }} />
            <span className="flex-1 truncate">{d.label}</span>
            <span className="font-semibold tabular-nums">{d.value}</span>
            <span className="w-20 text-end text-xs text-muted tabular-nums">{F.montantCourt(d.montant)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const NIVEAUX: Record<string, { label: string; cls: string }> = {
  depassement: { label: "Dépassée", cls: "bg-[#E94E1B]/12 text-danger border-[#E94E1B]/40" },
  echeance: { label: "Aujourd'hui", cls: "bg-[#CE651B]/12 text-warn border-[#CE651B]/40" },
  imminente: { label: "Imminente", cls: "bg-[#CE651B]/12 text-warn border-[#CE651B]/40" },
  rappel: { label: "Rappel", cls: "bg-accent-soft text-accent border-accent/30" },
};

function Alertes({ alertes, onOpen }: { alertes: Alerte[]; onOpen: (id: string) => void }) {
  if (!alertes.length) return <Vide>Aucune échéance à surveiller aujourd'hui. 🎉</Vide>;
  return (
    <ul className="divide-y divide-line">
      {alertes.map((a, i) => {
        const n = NIVEAUX[a.niveau] ?? { label: a.niveau, cls: "border-line text-muted" };
        return (
          <li key={i} className="flex items-center gap-3 py-2.5">
            <span className={`shrink-0 rounded-full border px-2 py-0.5 text-xs font-semibold ${n.cls}`}>{n.label}</span>
            <div className="min-w-0 flex-1">
              <p className="text-sm"><LienMarche id={a.marche_id} onOpen={onOpen} /> · {a.code} {a.intitule}</p>
              <p className="text-xs text-muted">Échéance {F.date(a.echeance)} · responsable : {F.role(a.responsable_role)}</p>
            </div>
            <span className={`shrink-0 text-sm font-bold tabular-nums ${a.jours_restants < 0 ? "text-danger" : "text-warn"}`}>
              {a.jours_restants < 0 ? `+${-a.jours_restants} j` : `J-${a.jours_restants}`}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function Decisions({ decisions, onOpen }: { decisions: Decision[]; onOpen: (id: string) => void }) {
  if (!decisions.length) return <Vide>Aucune décision en attente dans votre périmètre.</Vide>;
  const tri = [...decisions].sort((a, b) => (a.pour === "action" ? -1 : 0) - (b.pour === "action" ? -1 : 0));
  return (
    <ul className="space-y-2">
      {tri.map((d) => (
        <li key={`${d.type}-${d.id}`} className={`rounded-xl border px-3.5 py-2.5 ${d.pour === "action" ? "border-orange/40 bg-orange/5" : "border-line bg-surface-2"}`}>
          <div className="flex items-start gap-2">
            <p className="flex-1 text-sm" dir="auto">{V.objetDecision(d)}</p>
            {d.pour === "action" && <span className="shrink-0 rounded-full bg-orange px-2 py-0.5 text-[11px] font-bold text-white">À vous</span>}
          </div>
          <p className="mt-1 text-xs text-muted">
            {d.marche_id ? <LienMarche id={d.marche_id} onOpen={onOpen} /> : "Hors marché"} · {(d.qui_decide || "").split(",").map(F.role).join(", ")}
            {d.depuis ? ` · depuis le ${F.date(d.depuis)}` : ""}
          </p>
        </li>
      ))}
    </ul>
  );
}

export function ListeAvancement({ items, onOpen }: { items: Avancement[]; onOpen: (id: string) => void }) {
  const lignes = items.filter((a) => a.avancement_pct !== null);
  if (!lignes.length) return <Vide>Aucun relevé d'avancement physique enregistré.</Vide>;
  return (
    <div>
      <ul className="space-y-4">
        {lignes.sort((a, b) => Number(a.ecart_pct_points ?? 999) - Number(b.ecart_pct_points ?? 999)).map((a) => {
          const ecart = a.ecart_pct_points === null ? null : Number(a.ecart_pct_points);
          return (
            <li key={a.id}>
              <div className="mb-1.5 flex items-baseline gap-2 text-sm">
                <LienMarche id={a.id} onOpen={onOpen} />
                <span className="min-w-0 flex-1 truncate text-muted">{F.objet(a.objet)}</span>
                <span className="shrink-0 font-bold tabular-nums">{F.nombre(a.avancement_pct)} %</span>
              </div>
              <BarreAvancement avancement={Number(a.avancement_pct)} temps={a.temps_ecoule_pct === null ? null : Number(a.temps_ecoule_pct)} ecart={ecart} />
              <p className="mt-1 text-xs text-muted">
                {a.temps_ecoule_pct !== null ? <>Délai écoulé : <strong className="text-ink">{F.nombre(a.temps_ecoule_pct)} %</strong> · écart <strong style={{ color: ecart !== null && ecart < -5 ? "var(--danger)" : "var(--ok)" }}>{F.nombre(ecart)} pts</strong> · échéance {F.date(a.echeance)}</>
                  : "Comparaison au délai indisponible"} · relevé du {F.date(a.date_releve)}
              </p>
            </li>
          );
        })}
      </ul>
      <p className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span className="flex items-center gap-1.5"><span className="h-3 w-0.5 rounded bg-ink/70" /> délai écoulé</span>
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-vert" /> écart ≥ −5 pts</span>
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-orange-brule" /> −5 à −20 pts</span>
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-orange" /> &lt; −20 pts</span>
      </p>
    </div>
  );
}

export function TablePaiements({ paiements, onOpen }: { paiements: Paiement[]; onOpen?: (id: string) => void }) {
  if (!paiements.length) return <Vide>Aucun décompte enregistré.</Vide>;
  return (
    <div className="-mx-2 overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-start text-xs text-muted">
          <th className="px-2 py-1.5 text-start font-medium">Marché</th><th className="px-2 py-1.5 text-start font-medium">Décompte</th>
          <th className="px-2 py-1.5 text-start font-medium">Étape</th><th className="px-2 py-1.5 text-end font-medium">Montant</th>
          <th className="px-2 py-1.5 text-end font-medium">Délai</th>
        </tr></thead>
        <tbody className="divide-y divide-line">
          {paiements.map((p) => (
            <tr key={`${p.marche_id}-${p.decompte}`}>
              <td className="px-2 py-2">{onOpen ? <LienMarche id={p.marche_id} onOpen={onOpen} /> : p.marche_id}</td>
              <td className="px-2 py-2">{p.decompte}</td>
              <td className="px-2 py-2"><span className={`rounded-full px-2 py-0.5 text-xs font-medium ${p.etape === "paiement" ? "bg-vert/12 text-ok" : "bg-orange/12 text-warn"}`}>
                {F.ETAPES_PAIEMENT[p.etape] ?? p.etape}</span> <span className="text-xs text-muted">{F.date(p.date)}</span></td>
              <td className="px-2 py-2 text-end tabular-nums">{F.montant(p.montant)}</td>
              <td className="px-2 py-2 text-end text-xs tabular-nums text-muted">
                {p.en_attente_depuis !== null ? <span className="font-semibold text-warn">en attente {p.en_attente_depuis} j</span>
                  : p.jours_constatation_mandatement !== null ? `${p.jours_constatation_mandatement} j → mandat` : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Passation({ marches, onOpen }: { marches: MarcheResume[]; onOpen: (id: string) => void }) {
  const liste = marches.filter((m) => ["programmation", "preparation", "publication", "ouverture", "evaluation"].includes(m.phase ?? ""));
  if (!liste.length) return <Vide>Aucun dossier en passation.</Vide>;
  const auj = new Date(); auj.setHours(0, 0, 0, 0);
  return (
    <ul className="divide-y divide-line">
      {liste.map((m) => {
        const dlo = m.date_limite_offres ? Math.round((new Date(`${m.date_limite_offres}T00:00:00`).getTime() - auj.getTime()) / 86400000) : null;
        return (
          <li key={m.id} className="flex items-center gap-3 py-2.5">
            <span aria-hidden className="h-9 w-1 shrink-0 rounded-full" style={{ background: F.phase(m.phase).couleur }} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm"><LienMarche id={m.id} onOpen={onOpen} /> · {F.objet(m.objet)}</p>
              <p className="text-xs text-muted">{F.phase(m.phase).label} · {F.nature(m.nature)} · {F.montantCourt(m.montant_ttc)}</p>
            </div>
            {dlo !== null && <span className={`shrink-0 text-xs font-semibold ${dlo >= 0 ? "text-accent" : "text-muted"}`}>
              <CalendarClock aria-hidden className="me-1 inline size-3.5" />{dlo >= 0 ? `offres J-${dlo}` : `offres closes`}</span>}
          </li>
        );
      })}
    </ul>
  );
}

export function TableMarches({ marches, onOpen, limite }: { marches: MarcheResume[]; onOpen: (id: string) => void; limite?: number }) {
  const liste = limite ? [...marches].sort((a, b) => Number(b.montant_ttc) - Number(a.montant_ttc)).slice(0, limite) : marches;
  if (!liste.length) return <Vide>Aucun marché.</Vide>;
  return (
    <div className="-mx-2 overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-xs text-muted">
          <th className="px-2 py-1.5 text-start font-medium">Marché</th><th className="px-2 py-1.5 text-start font-medium">Phase</th>
          <th className="hidden px-2 py-1.5 text-start font-medium md:table-cell">Direction</th>
          <th className="hidden px-2 py-1.5 text-start font-medium lg:table-cell">Titulaire</th>
          <th className="px-2 py-1.5 text-end font-medium">Montant</th>
        </tr></thead>
        <tbody className="divide-y divide-line">
          {liste.map((m) => (
            <tr key={m.id} onClick={() => onOpen(m.id)} className="cursor-pointer transition-colors hover:bg-surface-2">
              <td className="max-w-0 px-2 py-2.5 sm:w-[45%]">
                <p className="font-semibold text-accent" dir="ltr">{m.id}</p>
                <p className="truncate text-xs text-muted">{F.objet(m.objet)}</p>
              </td>
              <td className="px-2 py-2.5"><span className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap">
                <span aria-hidden className="size-2 rounded-full" style={{ background: F.phase(m.phase).couleur }} />{F.phase(m.phase).label}</span></td>
              <td className="hidden px-2 py-2.5 text-xs md:table-cell">{F.direction(m.direction)}</td>
              <td className="hidden max-w-48 truncate px-2 py-2.5 text-xs lg:table-cell">{m.titulaire || "—"}</td>
              <td className="px-2 py-2.5 text-end whitespace-nowrap tabular-nums">{F.montantCourt(m.montant_ttc)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Squelette() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Chargement du tableau de bord">
      <div className="h-28 animate-pulse rounded-2xl bg-surface-3" />
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="h-28 animate-pulse rounded-2xl bg-surface-3" />)}</div>
      <div className="grid gap-4 xl:grid-cols-2">{[0, 1].map((i) => <div key={i} className="h-64 animate-pulse rounded-2xl bg-surface-3" />)}</div>
    </div>
  );
}

export function Dashboard({ tableau, erreur, onAsk, onOpen, onRefresh, onVoirMarches, nom }: {
  tableau: Tableau | null; erreur: string; onAsk: (q: string) => void; onOpen: (id: string) => void; onRefresh: () => void;
  onVoirMarches: () => void; nom: string;
}) {
  if (erreur) return <div role="alert" className="rounded-2xl border border-danger/40 bg-surface p-6 text-danger">Tableau de bord indisponible : {erreur}</div>;
  if (!tableau) return <Squelette />;
  const d = tableau.donnees;
  const blocs = tableau.profil.blocs;
  const nbAction = (d.decisions ?? []).filter((x) => x.pour === "action").length;
  const compte = d.alertes_compte ?? {};
  const k1 = (d.indicateurs ?? []).find((k: any) => k.code === "K01")?.valeur ?? {};
  const phaseMax = Object.entries(k1 as Record<string, number>).sort((a, b) => Number(b[1]) - Number(a[1]))[0];
  const marches = d.marches ?? [];
  const enPassation = marches.filter((m) => ["programmation", "preparation", "publication", "ouverture", "evaluation"].includes(m.phase ?? "")).length;
  const contenu: Record<string, ReactNode> = {
    phases: <Bloc key="phases" titre="Où en sont les marchés" icon={<PieChart />} question="Explique l'indicateur K01." onAsk={onAsk}
      resume={phaseMax ? `${marches.length} marchés suivis ; l'étape la plus chargée est « ${F.phase(phaseMax[0]).label} » (${phaseMax[1]}).` : undefined}>
      <Phases indicateurs={d.indicateurs ?? []} /></Bloc>,
    alertes: <Bloc key="alertes" titre="Délais à surveiller" icon={<TriangleAlert />} question="Explique les alertes en cours." onAsk={onAsk}
      resume={V.resumeAlertes(d.alertes ?? [])} detail={(d.alertes ?? []).length ? <Alertes alertes={d.alertes ?? []} onOpen={onOpen} /> : undefined}>
      <V.AlertesVisuel alertes={d.alertes ?? []} compte={compte} onOpen={onOpen} /></Bloc>,
    decisions: <Bloc key="decisions" titre="Ce qui vous attend" icon={<ClipboardCheck />} question="Quelles décisions sont en attente ?" onAsk={onAsk}
      resume={nbAction ? `${nbAction} demande${nbAction > 1 ? "s" : ""} attend${nbAction > 1 ? "ent" : ""} votre décision.` : "Rien ne dépend de vous pour l'instant."}
      detail={(d.decisions ?? []).length ? <Decisions decisions={d.decisions ?? []} onOpen={onOpen} /> : undefined}>
      <V.DecisionsVisuel decisions={d.decisions ?? []} onOpen={onOpen} /></Bloc>,
    avancement: <Bloc key="avancement" titre="Les chantiers avancent-ils au bon rythme ?" icon={<Activity />} className="@4xl:col-span-2"
      question="Explique l'avancement physique des marchés en exécution." onAsk={onAsk} resume={V.resumeAvancement(d.avancement ?? [])}
      detail={<ListeAvancement items={d.avancement ?? []} onOpen={onOpen} />}>
      <V.AvancementVisuel items={d.avancement ?? []} onOpen={onOpen} /></Bloc>,
    paiements: <Bloc key="paiements" titre="Paiement des factures" icon={<Receipt />} question="Explique l'indicateur K07." onAsk={onAsk}
      resume={V.resumePaiements(d.paiements ?? [])} detail={(d.paiements ?? []).length ? <TablePaiements paiements={d.paiements ?? []} onOpen={onOpen} /> : undefined}>
      <V.PaiementsVisuel paiements={d.paiements ?? []} onOpen={onOpen} /></Bloc>,
    passation: <Bloc key="passation" titre="Appels d'offres en cours" icon={<FileSearch />} question="Explique l'indicateur K01." onAsk={onAsk}
      resume={enPassation ? `${enPassation} marché${enPassation > 1 ? "s" : ""} en cours d'attribution, de la préparation à l'examen des offres.` : "Aucun appel d'offres en cours."}
      detail={enPassation ? <Passation marches={marches} onOpen={onOpen} /> : undefined}>
      <V.PassationVisuel marches={marches} onOpen={onOpen} /></Bloc>,
    marches: <Bloc key="marches" titre="Les plus gros marchés" icon={<FolderKanban />} className="@4xl:col-span-2"
      question="Présente les marchés les plus critiques." onAsk={onAsk}
      action={<button type="button" onClick={onVoirMarches} className="hidden items-center gap-1 text-sm font-medium text-accent hover:underline sm:inline-flex">Tous les marchés <ArrowRight aria-hidden className="size-4" /></button>}>
      <V.MarchesTuiles marches={marches} onOpen={onOpen} /></Bloc>,
  };
  return (
    <div className="@container space-y-5">
      <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
        className="afi-panneau relative overflow-hidden rounded-3xl px-6 py-6 text-white shadow-lg sm:px-8">
        <span aria-hidden className="pointer-events-none absolute -end-10 -bottom-16 size-56 rounded-full border-[18px] border-white/10" />
        <div className="relative flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1">
            <p className="text-sm text-white/80">Bonjour {nom} 👋 · {F.date(tableau.date_calcul)}</p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight sm:text-3xl">{tableau.profil.titre}</h1>
            <p className="mt-1 max-w-xl text-white/90">{tableau.profil.sous_titre}</p>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={onRefresh} aria-label="Actualiser le tableau de bord" title="Actualiser"
              className="rounded-full bg-white/15 p-2.5 hover:bg-white/25"><RefreshCw aria-hidden className="size-4" /></button>
            <button type="button" onClick={() => onAsk("Présente les marchés les plus critiques.")}
              className="inline-flex items-center gap-2 rounded-full bg-white py-1.5 ps-1.5 pe-4 font-semibold text-bleu-fonce shadow hover:bg-white/90">
              <DaliAvatar size={32} /> Résumer avec Dali
            </button>
          </div>
        </div>
      </motion.section>
      {blocs.length === 0 ? <Vide>Aucun tableau de bord n'est associé à votre rôle. Dali reste disponible pour vos questions.</Vide> : <>
        {tableau.cartes.length > 0 && <Cartes cartes={tableau.cartes} onAsk={onAsk} />}
        <div className="grid gap-4 @4xl:grid-cols-2">{blocs.filter((b) => b !== "chiffres").map((b) => contenu[b])}</div>
        <p className="text-center text-xs text-muted">Tous les chiffres sont calculés par l'application à partir des données enregistrées, jamais inventés par Dali.</p>
      </>}
    </div>
  );
}
