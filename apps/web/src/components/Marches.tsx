// Liste des marchés visibles (recherche, filtre par phase) et fiche d'un marché.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, Building2, CalendarClock, CheckCircle2, Circle, FileText, Search, Wallet } from "lucide-react";
import { api, type FicheMarche, type MarcheResume } from "../api";
import * as F from "../lib/format";
import { CourbeAvancement } from "./Charts";
import { DemanderDali, ListeAvancement, TableMarches, TablePaiements } from "./Dashboard";
import { ProgressPanel } from "./ProgressPanel";
import { DaliAvatar } from "./Dali";

export function Marches({ marches, onOpen, onAsk }: { marches: MarcheResume[]; onOpen: (id: string) => void; onAsk: (q: string) => void }) {
  const [q, setQ] = useState("");
  const [ph, setPh] = useState<string | null>(null);
  const comptes = useMemo(() => marches.reduce<Record<string, number>>((a, m) => ({ ...a, [m.phase ?? ""]: (a[m.phase ?? ""] ?? 0) + 1 }), {}), [marches]);
  const liste = marches.filter((m) => (!ph || m.phase === ph) &&
    (!q.trim() || `${m.id} ${F.objet(m.objet)} ${m.titulaire ?? ""} ${F.direction(m.direction)}`.toLowerCase().includes(q.trim().toLowerCase())));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold text-bleu-fonce dark:text-ink">Marchés</h1>
          <p className="text-sm text-muted">{marches.length} marché(s) dans votre périmètre</p>
        </div>
        <DemanderDali question="Présente les marchés les plus critiques." onAsk={onAsk} label="Quels marchés surveiller ?" />
      </div>
      <div className="rounded-2xl border border-line bg-surface p-4 shadow-sm">
        <div className="relative">
          <Search aria-hidden className="pointer-events-none absolute start-3.5 top-1/2 size-[18px] -translate-y-1/2 text-muted" />
          <label htmlFor="recherche-marches" className="sr-only">Rechercher un marché</label>
          <input id="recherche-marches" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Référence, objet, titulaire, direction…"
            className="w-full rounded-xl border border-line-strong bg-surface-2 py-2.5 ps-11 pe-3 text-sm focus:border-accent focus:outline-none" />
        </div>
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Filtrer par phase">
          <Puce actif={!ph} onClick={() => setPh(null)}>Toutes · {marches.length}</Puce>
          {Object.keys(F.PHASES).filter((p) => comptes[p]).map((p) => (
            <Puce key={p} actif={ph === p} onClick={() => setPh(ph === p ? null : p)} couleur={F.phase(p).couleur}>{F.phase(p).label} · {comptes[p]}</Puce>
          ))}
        </div>
      </div>
      <div className="rounded-2xl border border-line bg-surface px-4 py-2 shadow-sm"><TableMarches marches={liste} onOpen={onOpen} /></div>
    </div>
  );
}

function Puce({ actif, onClick, couleur, children }: { actif: boolean; onClick: () => void; couleur?: string; children: ReactNode }) {
  return (
    <button type="button" aria-pressed={actif} onClick={onClick}
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm transition-colors ${actif ? "border-accent bg-accent text-accent-ink" : "border-line bg-surface hover:border-accent"}`}>
      {couleur && <span aria-hidden className="size-2 rounded-full" style={{ background: couleur }} />}{children}
    </button>
  );
}

function Stat({ icon, label, children, sub }: { icon: ReactNode; label: string; children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-4 shadow-sm">
      <p className="flex items-center gap-2 text-sm text-muted [&>svg]:size-4">{icon}{label}</p>
      <div className="mt-1.5 text-xl font-bold text-ink">{children}</div>
      {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
    </div>
  );
}

const ONGLETS = [["apercu", "Aperçu"], ["avancement", "Avancement"], ["paiements", "Décomptes"], ["contrat", "Contrat"]] as const;

export function FicheMarchePage({ id, onBack, onAsk, onOpen, busy, send }: {
  id: string; onBack: () => void; onAsk: (q: string) => void; onOpen: (id: string) => void; busy: boolean; send: (t: string) => Promise<boolean>;
}) {
  const [fiche, setFiche] = useState<FicheMarche | null>(null);
  const [err, setErr] = useState("");
  const [onglet, setOnglet] = useState<(typeof ONGLETS)[number][0]>("apercu");
  useEffect(() => { setFiche(null); setErr(""); api<FicheMarche>(`/api/marches/${encodeURIComponent(id)}`).then(setFiche).catch((e) => setErr(e.message)); }, [id]);
  if (err) return <div role="alert" className="rounded-2xl border border-danger/40 bg-surface p-6 text-danger">{err}</div>;
  if (!fiche) return <div className="h-72 animate-pulse rounded-3xl bg-surface-3" aria-busy="true" />;
  const m = fiche.marche, av = fiche.avancement, c = m.contrat || {};
  const enExec = m.phase === "execution";
  const questions = enExec
    ? [`Consulter l'historique des relevés d'avancement physique pour ${m.id}.`, `Calcule les pénalités de retard du marché ${m.id}.`, `Quelles sont les échéances du marché ${m.id} ?`]
    : [`Quelles sont les prochaines étapes du marché ${m.id} ?`, `Quelles sont les échéances du marché ${m.id} ?`];
  return (
    <div className="@container space-y-5">
      <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="afi-panneau relative overflow-hidden rounded-3xl px-6 pt-5 pb-6 text-white shadow-lg sm:px-8">
        <span aria-hidden className="pointer-events-none absolute -end-12 -top-20 size-64 rounded-full border-[22px] border-white/10" />
        <button type="button" onClick={onBack} className="relative inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1.5 text-sm font-medium hover:bg-white/25">
          <ArrowLeft aria-hidden className="size-4 rtl:rotate-180" /> Retour
        </button>
        <p className="relative mt-4 text-sm font-semibold tracking-wide text-white/80" dir="ltr">{m.id}</p>
        <h1 className="relative mt-1 max-w-3xl text-2xl font-bold tracking-tight sm:text-3xl">{F.objet(m.objet)}</h1>
        <div className="relative mt-3 flex flex-wrap gap-2 text-sm">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1"><span className="size-2 rounded-full" style={{ background: F.phase(m.phase).couleur }} />{F.phase(m.phase).label}</span>
          <span className="rounded-full bg-white/15 px-3 py-1">{F.nature(m.nature)}</span>
          <span className="rounded-full bg-white/15 px-3 py-1">Direction {F.direction(m.direction)}</span>
          <span className="rounded-full bg-white/15 px-3 py-1">{F.procedure(m.procedure)}</span>
        </div>
        <button type="button" onClick={() => onAsk(questions[0])}
          className="relative mt-5 flex w-full items-center justify-center gap-2 rounded-2xl bg-white py-2.5 font-semibold text-bleu-fonce shadow hover:bg-white/90 sm:w-auto sm:px-6">
          <DaliAvatar size={30} /> Demander à Dali
        </button>
      </motion.section>

      <div className="grid grid-cols-2 gap-3 @3xl:grid-cols-4">
        <Stat icon={<Wallet />} label={m.montant_contractuel ? "Montant du marché" : "Montant estimé"} sub="TTC">{F.montant(m.montant_ttc)}</Stat>
        <Stat icon={<Building2 />} label="Titulaire"><span className="block text-base leading-snug">{m.titulaire || <span className="text-muted">Non attribué</span>}</span></Stat>
        {enExec ? <>
          <Stat icon={<CheckCircle2 />} label="Avancement déclaré" sub={av?.date_releve ? `relevé du ${F.date(av.date_releve)}` : "aucun relevé"}>
            {av?.avancement_pct != null ? `${F.nombre(av.avancement_pct)} %` : "—"}</Stat>
          <Stat icon={<CalendarClock />} label="Échéance contractuelle" sub={av?.temps_ecoule_pct != null ? `${F.nombre(av.temps_ecoule_pct)} % du délai écoulé` : undefined}>
            {F.date(av?.echeance)}</Stat>
        </> : <>
          <Stat icon={<CalendarClock />} label="Date limite des offres">{F.date(m.date_limite_offres)}</Stat>
          <Stat icon={<FileText />} label="Procédure">{F.procedure(m.procedure)}</Stat>
        </>}
      </div>

      <div className="rounded-2xl border border-line bg-surface shadow-sm">
        <div role="tablist" aria-label="Sections du marché" className="flex overflow-x-auto border-b border-line px-2">
          {ONGLETS.map(([k, l]) => (
            <button key={k} role="tab" aria-selected={onglet === k} onClick={() => setOnglet(k)}
              className={`relative px-4 py-3 text-sm font-medium whitespace-nowrap ${onglet === k ? "text-accent" : "text-muted hover:text-ink"}`}>
              {l}{onglet === k && <motion.span layoutId="onglet" className="absolute inset-x-2 -bottom-px h-0.5 rounded bg-accent" />}
            </button>
          ))}
        </div>
        <div role="tabpanel" className="p-5">
          {onglet === "apercu" && (
            <div className="grid gap-6 @3xl:grid-cols-2">
              <div>
                <h3 className="mb-3 font-semibold">Contractualisation</h3>
                {fiche.contractualisation?.etapes?.length ? (
                  <ol className="relative space-y-4 border-s-2 border-line ps-5">
                    {fiche.contractualisation.etapes.map((e) => (
                      <li key={e.etape} className="relative">
                        <span className="absolute -start-[31px] top-0.5 grid size-5 place-items-center rounded-full bg-surface">
                          {e.faite ? <CheckCircle2 aria-hidden className="size-5 text-ok" /> : <Circle aria-hidden className="size-5 text-line-strong" />}
                        </span>
                        <p className={`text-sm font-medium ${e.faite ? "" : "text-muted"}`}>{e.libelle.charAt(0).toUpperCase() + e.libelle.slice(1)}</p>
                        <p className="text-xs text-muted">{e.faite ? `${F.date(e.date)} · ${e.piece ?? ""}` : "À faire"}</p>
                      </li>
                    ))}
                  </ol>
                ) : <p className="text-sm text-muted">Pas encore de contractualisation.</p>}
              </div>
              <div>
                <h3 className="mb-3 font-semibold">Alertes</h3>
                {fiche.alertes.length ? <ul className="space-y-2">{fiche.alertes.map((a, i) => (
                  <li key={i} className="rounded-xl border border-orange/40 bg-orange/5 px-3.5 py-2.5 text-sm">
                    <strong>{a.code}</strong> {a.intitule} · échéance {F.date(a.echeance)}
                    <span className="ms-2 font-bold text-danger">{a.jours_restants < 0 ? `+${-a.jours_restants} j` : `J-${a.jours_restants}`}</span>
                  </li>))}</ul> : <p className="text-sm text-muted">Aucune alerte sur ce marché.</p>}
                <h3 className="mt-6 mb-2 font-semibold">Demander à Dali</h3>
                <div className="flex flex-wrap gap-2">{questions.map((q) => <DemanderDali key={q} question={q} onAsk={onAsk} label={q.replace(` du marché ${m.id}`, "").replace(` pour ${m.id}`, "").replace(/[.?]$/, "")} compact />)}</div>
              </div>
            </div>
          )}
          {onglet === "avancement" && (
            enExec ? <div className="space-y-5">
              <CourbeAvancement serie={av?.serie ?? []} debut={m.date_ordre_service} echeance={av?.echeance} />
              {av && <ListeAvancement items={[av]} onOpen={onOpen} />}
              <ProgressPanel busy={busy} onRecord={send} onConsult={(mid) => send(`Consulter l'historique des relevés d'avancement physique pour ${mid}.`)} marcheId={m.id} />
            </div> : <p className="text-sm text-muted">Le suivi de l'avancement physique commence à l'ordre de service de commencement.</p>
          )}
          {onglet === "paiements" && <TablePaiements paiements={fiche.paiements} />}
          {onglet === "contrat" && (
            <dl className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
              {[["Ordre de service de commencement", F.date(c.date_ordre_service_commencement)],
                ["Délai d'exécution", c.delai_execution ? `${c.delai_execution.valeur} ${String(c.delai_execution.unite).replace(/_/g, " ")}` : "—"],
                ["Source du délai", c.delai_execution?.source ?? "—"],
                ["Montant HT", F.montant(c.montant_marche_ht)],
                ["Pénalités de retard", c.penalites ? `${Number(c.penalites.taux_par_jour) * 1000} ‰ par jour, plafond ${c.penalites.plafond_pct} %` : "—"],
                ["Cautionnement définitif", c.garanties?.cautionnement_definitif_pct ? `${c.garanties.cautionnement_definitif_pct} %` : "—"],
                ["Délai de garantie", c.garanties?.delai_garantie_mois ? `${c.garanties.delai_garantie_mois} mois` : "—"],
                ["Réception définitive", F.date(c.date_reception_definitive)],
              ].map(([k, v]) => <div key={k} className="border-b border-line pb-2"><dt className="text-xs text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>)}
            </dl>
          )}
        </div>
      </div>
    </div>
  );
}
