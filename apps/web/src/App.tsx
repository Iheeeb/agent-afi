import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ClipboardCheck, FolderKanban, LayoutDashboard, LogOut, MessageSquare, Moon, PanelLeftClose, PanelLeftOpen, Plus, Sun } from "lucide-react";
import { api, setOnUnauthorized, type Conv, type Me, type Tableau, type Validation, type ValidationInboxItem, type ValidationResult } from "./api";
import { currentTheme, toggleTheme } from "./theme";
import { Login } from "./components/Login";
import { Palette, type Cmd } from "./components/Palette";
import { Tricolore } from "./components/Tricolore";
import { ValidationInbox } from "./components/ValidationInbox";
import { Notifications, urgences } from "./components/Notifications";
import { DaliAvatar, DaliLauncher, DaliPanel, type EtatDali } from "./components/Dali";
import { Dashboard } from "./components/Dashboard";
import { FicheMarchePage, Marches } from "./components/Marches";
import * as F from "./lib/format";

type Etat = { pret: boolean | null; etat: string; modele: string };
type Page = { nom: "tableau" } | { nom: "marches" } | { nom: "marche"; id: string } | { nom: "validations" };

const lirePage = (): Page => {
  const h = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
  if (h.startsWith("marches/")) return { nom: "marche", id: h.slice(8) };
  if (h === "marches") return { nom: "marches" };
  if (h === "validations") return { nom: "validations" };
  return { nom: "tableau" };
};
const aller = (p: Page) => { location.hash = p.nom === "marche" ? `/marches/${encodeURIComponent(p.id)}` : `/${p.nom}`; };

const SUGGESTIONS: Record<string, string[]> = {
  direction_generale: ["Présente les marchés les plus critiques.", "Quelles décisions sont en attente ?", "Explique l'indicateur K05.", "Explique l'avancement physique des marchés en exécution."],
  direction_technique: ["Explique l'avancement physique des marchés en exécution.", "Explique les alertes en cours.", "Calcule les pénalités de retard du marché AFI-2025-102."],
  direction_financiere: ["Explique l'indicateur K07.", "Explique l'indicateur K06.", "Quelles décisions sont en attente ?"],
  membre_commission: ["Quels marchés sont en cours de passation ?", "Quelles décisions sont en attente ?", "Explique l'indicateur K08."],
  service_marches: ["Quelles décisions sont en attente ?", "Un marché de travaux de 350 000 DT relève-t-il de la procédure simplifiée ?", "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.", "Explique les alertes en cours."],
};
const SUGGESTIONS_DEFAUT = ["Quelles décisions sont en attente ?", "Un marché de travaux de 350 000 DT relève-t-il de la procédure simplifiée ?", "Explique les alertes en cours."];

export default function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [page, setPage] = useState<Page>(lirePage());
  const [tableau, setTableau] = useState<Tableau | null>(null);
  const [errTableau, setErrTableau] = useState("");
  const [validations, setValidations] = useState<ValidationInboxItem[]>([]);
  const [convs, setConvs] = useState<Conv[]>([]);
  const [current, setCurrent] = useState<Conv | null>(null);
  const [busy, setBusy] = useState(false);
  const [, force] = useState(0);
  const [toast, setToast] = useState("");
  const [nav, setNav] = useState(true);
  const [dali, setDali] = useState(() => localStorage.getItem("afi-dali") !== "ferme" && matchMedia("(min-width: 1280px)").matches);
  const [grand, setGrand] = useState(false);
  const [palette, setPalette] = useState(false);
  const [theme, setTheme] = useState(currentTheme());
  const [etat, setEtat] = useState<Etat>({ pret: null, etat: "", modele: "" });
  const [voix, setVoix] = useState({ locale: false, max: 30 });
  const input = useRef<HTMLTextAreaElement>(null);
  const toastT = useRef(0);

  const notify = useCallback((m: string) => { setToast(m); clearTimeout(toastT.current); toastT.current = window.setTimeout(() => setToast(""), 5000); }, []);
  useEffect(() => { setOnUnauthorized(() => setMe(null)); api<Me>("/api/me").then(setMe).catch(() => setMe(null)); }, []);
  useEffect(() => { const f = () => setPage(lirePage()); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  useEffect(() => { document.getElementById("contenu")?.scrollTo({ top: 0 }); }, [page]);
  useEffect(() => { localStorage.setItem("afi-dali", dali ? "ouvert" : "ferme"); }, [dali]);

  useEffect(() => { // état du modèle : prêt / secours / indisponible
    let stop = false;
    const poll = async () => {
      try {
        const [h, i] = await Promise.all([api("/health"), api("/api/info")]);
        if (!stop) setEtat((e) => ({ pret: !!h.pret, etat: e.etat || i.etat_llm || "", modele: i.llm_model || i.llm_provider }));
      } catch { if (!stop) setEtat((e) => ({ ...e, pret: false, etat: "serveur injoignable" })); }
    };
    poll(); const iv = setInterval(poll, 30000);
    return () => { stop = true; clearInterval(iv); };
  }, []);

  const chargerTableau = useCallback(() => {
    setErrTableau("");
    api<Tableau>("/api/tableau").then(setTableau).catch((e) => setErrTableau(e.message));
    api<ValidationInboxItem[]>("/api/validations").then(setValidations).catch(() => {});
  }, []);

  useEffect(() => {
    if (!me) return;
    setCurrent(null); setTableau(null); chargerTableau();
    api<{ conversation_id: string; titre: string; maj: string }[]>("/api/conversations")
      .then((l) => setConvs(l.map((c) => ({ id: c.conversation_id, titre: c.titre, maj: c.maj, messages: null }))))
      .catch((e) => notify(`Erreur : ${e.message}`));
    api("/api/voix/config").then((v) => setVoix({ locale: v.stt_provider === "local", max: v.max_secondes || 30 })).catch(() => {});
  }, [me, notify, chargerTableau]);

  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((p) => !p); }
      else if (e.key === "Escape") { setPalette(false); setGrand(false); }
    };
    addEventListener("keydown", k); return () => removeEventListener("keydown", k);
  }, []);

  const nouvelle = () => { setCurrent(null); setTimeout(() => input.current?.focus()); };
  const creerConv = (): Conv => {
    const c: Conv = { id: crypto.randomUUID(), titre: "", maj: new Date().toISOString(), messages: [] };
    setConvs((l) => [c, ...l]); setCurrent(c); return c;
  };
  const touch = (c: Conv) => { c.maj = new Date().toISOString(); setConvs((l) => [c, ...l.filter((x) => x.id !== c.id)]); force((n) => n + 1); };

  const ouvrir = async (c: Conv) => {
    setCurrent(c);
    if (!c.messages) {
      try {
        const d = await api<{ messages: { role: string; contenu: string; donnees?: any }[] }>(`/api/conversations/${encodeURIComponent(c.id)}`);
        c.messages = d.messages.map((m) => m.role === "user" ? { role: "user" as const, contenu: m.contenu }
          : { role: "assistant" as const, data: (m.donnees && m.donnees.affichage) || { reponse: m.contenu, etiquette: "interne" } });
      } catch (e) { c.messages = []; notify(`Erreur : ${(e as Error).message}`); }
      force((n) => n + 1);
    }
  };

  const send = async (text: string, nouvelleConv = false): Promise<boolean> => {
    if (busy) return false;
    const c = nouvelleConv || !current ? creerConv() : current;
    c.messages ??= [];
    const historique = c.messages.map((m) => ({ role: m.role, contenu: m.role === "user" ? m.contenu : m.data.reponse || "" })).slice(-12);
    if (!c.titre) c.titre = text.slice(0, 60);
    c.messages.push({ role: "user", contenu: text });
    setBusy(true); touch(c);
    try {
      const r = await api("/api/chat", { conversation_id: c.id, historique, message: text });
      c.messages.push({ role: "assistant", data: { ...r, question: text } });
      if (r.chemin) setEtat((e) => ({ ...e, etat: r.chemin === "llm" ? "LLM local actif" : r.chemin === "deterministe" ? e.etat : "mode secours" }));
      if (r.validations?.length) { notify("Validation humaine requise : voir la carte dans la réponse."); chargerTableau(); }
    } catch (e) { c.messages.push({ role: "assistant", data: { erreur: (e as Error).message } }); }
    setBusy(false); touch(c);
    const last = c.messages.at(-1);
    return last?.role === "assistant" && !last.data.erreur;
  };

  // « Demander à Dali » depuis un tableau ou une fiche : nouvelle conversation, panneau ouvert.
  const demander = (q: string) => { setDali(true); void send(q, true); };

  const validationResult = (validation: Validation, result: ValidationResult) => {
    chargerTableau();
    if (validation.outil !== "record_physical_progress" || result.statut !== "executee") return;
    const preview = validation.apercu;
    if (preview && typeof preview === "object" && "marche_id" in preview && typeof preview.marche_id === "string") {
      demander(`Consulter l'historique des relevés d'avancement physique pour ${preview.marche_id}.`);
    }
  };

  const upload = async (f: File) => {
    const c = current ?? creerConv();
    c.messages ??= [];
    if (!c.titre) c.titre = f.name;
    c.messages.push({ role: "user", contenu: `Pièce jointe : ${f.name}` });
    setBusy(true); touch(c);
    const fd = new FormData(); fd.append("fichier", f);
    try {
      const r = await api("/api/upload", fd);
      c.messages.push({ role: "assistant", data: { reponse: `**Fichier importé** : ${r.fichier}\n\n${r.message}`, etiquette: "interne", agent: "passation",
        validations: r.validation ? [r.validation] : [], outils: [{ outil: "import_file", agent: "passation", statut: r.statut }] } });
      if (r.validation) notify("Validation humaine requise : voir la carte dans la réponse.");
    } catch (e) { c.messages.push({ role: "assistant", data: { erreur: (e as Error).message } }); }
    setBusy(false); touch(c);
  };

  const renommer = async (c: Conv, titre: string) => {
    try { await api(`/api/conversations/${encodeURIComponent(c.id)}`, { titre }, "PATCH"); c.titre = titre; force((n) => n + 1); notify("Conversation renommée."); }
    catch (e) { notify(`Erreur : ${(e as Error).message}`); }
  };
  const supprimer = async (c: Conv) => {
    try {
      if (c.messages === null || c.messages.length) await api(`/api/conversations/${encodeURIComponent(c.id)}`, null, "DELETE");
      setConvs((l) => l.filter((x) => x.id !== c.id)); if (current?.id === c.id) setCurrent(null); notify("Conversation supprimée.");
    } catch (e) { notify(`Erreur : ${(e as Error).message}`); }
  };
  const deconnexion = async () => { await api("/api/logout", {}).catch(() => {}); setMe(null); setConvs([]); setCurrent(null); setTableau(null); };
  const basculerTheme = () => setTheme(toggleTheme());

  const suggestions = SUGGESTIONS[tableau?.role ?? ""] ?? SUGGESTIONS_DEFAUT;
  const cmds: Cmd[] = useMemo(() => [
    { id: "nav-tableau", group: "Navigation", label: "Tableau de bord", icon: <LayoutDashboard className="size-4" />, run: () => aller({ nom: "tableau" }) },
    { id: "nav-marches", group: "Navigation", label: "Marchés", icon: <FolderKanban className="size-4" />, run: () => aller({ nom: "marches" }) },
    { id: "nav-validations", group: "Navigation", label: "Validations", icon: <ClipboardCheck className="size-4" />, run: () => aller({ nom: "validations" }) },
    { id: "new", group: "Dali", label: "Nouvelle conversation avec Dali", icon: <Plus className="size-4" />, run: () => { setDali(true); nouvelle(); } },
    ...suggestions.map((q, i) => ({ id: `sugg-${i}`, group: "Demander à Dali", label: q, icon: <MessageSquare className="size-4" />, run: () => demander(q) })),
    ...(tableau?.donnees.marches ?? []).map((m) => ({ id: `m-${m.id}`, group: "Marchés", label: `${m.id} · ${F.objet(m.objet)}`, icon: <FolderKanban className="size-4" />, run: () => aller({ nom: "marche", id: m.id }) })),
    { id: "theme", group: "Actions", label: theme === "dark" ? "Thème clair" : "Thème sombre", icon: theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />, run: basculerTheme },
    { id: "out", group: "Actions", label: "Se déconnecter", icon: <LogOut className="size-4" />, run: deconnexion },
  ], [convs, theme, busy, current, tableau, suggestions]); // eslint-disable-line react-hooks/exhaustive-deps

  if (me === undefined) return <div className="flex h-full items-center justify-center" role="status"><span className="sr-only">Chargement…</span><div className="size-6 animate-spin rounded-full border-2 border-line border-t-accent" /></div>;
  if (me === null) return <Login onLogged={setMe} />;

  const etatDali: EtatDali = busy ? "reflechit" : etat.pret === false ? "hors_ligne" : etat.etat === "mode secours" ? "secours" : "pret";
  const couleur = etat.pret === null ? "bg-line-strong" : !etat.pret ? "bg-orange" : etat.etat === "mode secours" ? "bg-orange-brule" : "bg-vert";
  const libelleEtat = etat.pret === null ? "état inconnu" : !etat.pret ? (etat.etat || "modèles en préparation") : etat.etat || "prêt";
  const urgent = urgences(me, tableau, validations);
  const aValider = urgent.validations.length;
  const actionsAttente = urgent.total;
  const roleLibelle = tableau?.profil.titre ?? me.roles.map(F.role).join(", ");
  const initiales = me.id.split(/[_\s-]/).map((s) => s[0]?.toUpperCase()).join("").slice(0, 2);
  const NAV = [
    { p: { nom: "tableau" } as Page, label: "Tableau de bord", icon: <LayoutDashboard aria-hidden className="size-5" />, actif: page.nom === "tableau" },
    { p: { nom: "marches" } as Page, label: "Marchés", icon: <FolderKanban aria-hidden className="size-5" />, actif: page.nom === "marches" || page.nom === "marche" },
    { p: { nom: "validations" } as Page, label: "Validations", icon: <ClipboardCheck aria-hidden className="size-5" />, actif: page.nom === "validations", badge: aValider },
  ];
  const panneau = (
    <DaliPanel me={me} convs={convs} current={current} busy={busy} etat={etatDali} suggestions={suggestions}
      expanded={grand} onExpand={setGrand} onClose={() => { setDali(false); setGrand(false); }}
      send={(t) => send(t)} upload={upload} ouvrir={ouvrir} nouvelle={nouvelle} renommer={renommer} supprimer={supprimer}
      voix={voix} notify={notify} inputRef={input} onValidationResult={validationResult} />
  );

  return (
    <div className="flex h-full flex-col">
      <a href="#saisie" className="sr-only focus:not-sr-only focus:fixed focus:start-2 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">Aller à la saisie</a>
      <header className="relative z-20 flex h-16 shrink-0 items-center gap-2 border-b border-line bg-surface px-3 lg:h-[76px] lg:px-5">
        <button className="hidden rounded-lg p-2 text-muted hover:bg-surface-3 md:block" aria-label={nav ? "Replier le menu" : "Déplier le menu"} aria-expanded={nav} onClick={() => setNav(!nav)}>
          {nav ? <PanelLeftClose aria-hidden className="size-5" /> : <PanelLeftOpen aria-hidden className="size-5" />}
        </button>
        <a href="#/tableau" className="shrink-0"><img src="/static/brand/logo-afi.png" alt="AFI, Agence Foncière Industrielle" className="h-10 w-auto rounded-lg bg-white p-0.5 lg:h-12" /></a>
        <span aria-hidden className="mx-1.5 hidden h-10 w-px bg-line sm:block" />
        <div className="hidden min-w-0 sm:block">
          <p className="truncate text-base font-bold tracking-wider text-bleu-fonce uppercase lg:text-xl dark:text-ink">Marchés publics</p>
          <div className="mt-0.5 flex items-center gap-2"><Tricolore /><p className="hidden truncate text-xs text-muted lg:block">Passation, exécution et pilotage, avec Dali</p></div>
        </div>
        <div className="ms-auto hidden border-e border-line pe-3 text-end leading-tight 2xl:block">
          <p className="text-sm font-semibold text-bleu-fonce dark:text-ink">République tunisienne</p>
          <p className="text-xs text-muted">Ministère de l'Industrie, des Mines et de l'Énergie</p>
        </div>
        <div className="ms-auto flex items-center gap-1 2xl:ms-0">
          <span className="hidden items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-xs text-muted lg:inline-flex" title={etat.modele}>
            <span aria-hidden className={`size-2 rounded-full ${couleur}`} /><span className="sr-only">État du modèle : </span>{libelleEtat}
          </span>
          <button onClick={basculerTheme} aria-label={theme === "dark" ? "Passer au thème clair" : "Passer au thème sombre"} className="rounded-lg p-2 text-muted hover:bg-surface-3">
            {theme === "dark" ? <Sun aria-hidden className="size-5" /> : <Moon aria-hidden className="size-5" />}
          </button>
          <Notifications u={urgent} onOpenMarche={(id) => aller({ nom: "marche", id })} onValidations={() => aller({ nom: "validations" })} />
          <div className="ms-1 hidden items-center gap-2.5 rounded-full border border-line py-1 ps-1 pe-3 md:flex">
            <span aria-hidden className="grid size-8 place-items-center rounded-full bg-gradient-to-br from-bleu to-bleu-fonce text-xs font-bold text-white">{initiales}</span>
            <span className="leading-tight"><span className="block text-sm font-semibold">{me.id}</span><span className="block text-xs text-muted">{roleLibelle}</span></span>
          </div>
          <button onClick={deconnexion} aria-label={`Se déconnecter (${me.id})`} title="Se déconnecter" className="rounded-lg p-2 text-muted hover:bg-surface-3"><LogOut aria-hidden className="size-5" /></button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <nav aria-label="Navigation principale" className={`hidden shrink-0 flex-col border-e border-line bg-surface py-4 transition-[width] md:flex ${nav ? "w-60 px-3" : "w-[76px] px-2"}`}>
          {NAV.map((n) => (
            <button key={n.label} type="button" onClick={() => aller(n.p)} aria-current={n.actif ? "page" : undefined} title={n.label}
              className={`relative mb-1 flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${n.actif ? "bg-accent text-accent-ink shadow-sm" : "text-muted hover:bg-surface-3 hover:text-ink"} ${nav ? "" : "justify-center"}`}>
              {n.icon}{nav && <span className="flex-1 text-start">{n.label}</span>}
              {!!n.badge && <span className={`grid min-w-5 place-items-center rounded-full px-1.5 text-[11px] font-bold ${n.actif ? "bg-white text-accent" : "bg-orange text-white"} ${nav ? "" : "absolute end-1 top-1"}`}>{n.badge}</span>}
            </button>
          ))}
          <div className="mt-auto">
            <button type="button" onClick={() => setDali(!dali)} aria-pressed={dali}
              className={`flex w-full items-center gap-3 rounded-2xl border p-2 text-start transition-colors ${dali ? "border-accent bg-accent-soft" : "border-line hover:border-accent"} ${nav ? "" : "justify-center"}`}>
              <DaliAvatar etat={etatDali} size={40} />
              {nav && <span className="leading-tight"><span className="block text-sm font-semibold text-bleu-fonce dark:text-ink">Dali</span><span className="block text-xs text-muted">{dali ? "Panneau ouvert" : "Ouvrir le panneau"}</span></span>}
            </button>
          </div>
        </nav>

        <main id="contenu" className="min-w-0 flex-1 overflow-y-auto pb-20 md:pb-0">
          <div className="mx-auto max-w-7xl px-4 py-5 lg:px-6">
            {page.nom === "tableau" && <Dashboard tableau={tableau} erreur={errTableau} onAsk={demander} onOpen={(id) => aller({ nom: "marche", id })}
              onRefresh={() => { setTableau(null); chargerTableau(); }} onVoirMarches={() => aller({ nom: "marches" })} nom={me.id} />}
            {page.nom === "marches" && <Marches marches={tableau?.donnees.marches ?? []} onOpen={(id) => aller({ nom: "marche", id })} onAsk={demander} />}
            {page.nom === "marche" && <FicheMarchePage id={page.id} onBack={() => history.length > 1 ? history.back() : aller({ nom: "marches" })}
              onAsk={demander} onOpen={(id) => aller({ nom: "marche", id })} busy={busy} send={(t) => { setDali(true); return send(t, true); }} />}
            {page.nom === "validations" && (
              <div className="space-y-4">
                <div><h1 className="text-2xl font-bold text-bleu-fonce dark:text-ink">Validations</h1>
                  </div>
                <ValidationInbox me={me} onValidationResult={validationResult} />
              </div>
            )}
          </div>
        </main>

        {dali && !grand && <aside className="hidden w-[420px] shrink-0 border-s border-line xl:block 2xl:w-[460px]">{panneau}</aside>}
      </div>

      <AnimatePresence>
        {dali && (grand || !matchMedia("(min-width: 1280px)").matches) && (
          <motion.div className="fixed inset-0 z-40 bg-black/40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onMouseDown={(e) => e.target === e.currentTarget && (grand ? setGrand(false) : setDali(false))}>
            <motion.div role="dialog" aria-modal="true" aria-label="Dali" initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 40 }}
              className={`absolute inset-y-0 end-0 w-full shadow-2xl ${grand ? "max-w-4xl" : "sm:max-w-[440px]"}`}>{panneau}</motion.div>
          </motion.div>
        )}
      </AnimatePresence>
      {!dali && <DaliLauncher onOpen={() => setDali(true)} attente={actionsAttente} />}

      <nav aria-label="Navigation" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-surface md:hidden">
        {NAV.map((n) => (
          <button key={n.label} type="button" onClick={() => aller(n.p)} aria-current={n.actif ? "page" : undefined}
            className={`relative flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px] font-medium ${n.actif ? "text-accent" : "text-muted"}`}>
            {n.icon}{n.label}
            {!!n.badge && <span className="absolute end-[30%] top-1 grid min-w-4 place-items-center rounded-full bg-orange px-1 text-[10px] font-bold text-white">{n.badge}</span>}
          </button>
        ))}
      </nav>

      <Palette open={palette} onClose={() => setPalette(false)} cmds={cmds} />
      <AnimatePresence>
        {toast && (
          <motion.div role="status" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }}
            className="fixed bottom-24 left-1/2 z-50 max-w-[90vw] -translate-x-1/2 rounded-xl border border-line bg-surface px-4 py-2 text-sm shadow-lg">{toast}</motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
