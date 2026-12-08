import { useEffect, useState } from "react";
import { BarChart3, Eye, EyeOff, Gavel, Landmark, Loader2, Lock, LogIn, ShieldCheck, User as UserIcon, Wrench } from "lucide-react";
import { Tricolore } from "./Tricolore";

const PANNEAUX = [
  { titre: "Passation", texte: "Procédure, seuils, délais, dossier et commission.", pastille: "bg-bleu-fonce", icon: <Gavel aria-hidden className="size-5" /> },
  { titre: "Exécution", texte: "Avancement, pénalités, avenants, garanties et paiements.", pastille: "bg-vert", icon: <Wrench aria-hidden className="size-5" /> },
  { titre: "Direction générale", texte: "Indicateurs et marchés critiques, en lecture seule.", pastille: "bg-orange-brule", icon: <BarChart3 aria-hidden className="size-5" /> },
];
import { motion } from "framer-motion";
import { api, type Me, type User } from "../api";
import { DALI_CORPS } from "./Dali";

export function Login({ onLogged }: { onLogged: (m: Me) => void }) {
  const [users, setUsers] = useState<User[]>([]);
  const [uid, setUid] = useState("");
  const [mdp, setMdp] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [voir, setVoir] = useState(false);
  useEffect(() => { api<User[]>("/api/users").then((u) => { setUsers(u); setUid(u[0]?.id ?? ""); }).catch((e) => setErr(e.message)); }, []);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { onLogged(await api<Me>("/api/login", { user_id: uid, mot_de_passe: mdp })); }
    catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  return (
    <main className="grid min-h-full lg:grid-cols-[46fr_54fr]">
      <section className="afi-panneau relative flex flex-col gap-6 overflow-hidden px-6 py-7 sm:gap-8 text-white sm:px-10 lg:px-14 lg:py-12">
        <div className="flex items-center gap-3">
          <span className="grid size-12 shrink-0 place-items-center rounded-2xl border border-white/20 bg-white/10"><Landmark aria-hidden className="size-5" /></span>
          <div className="leading-tight">
            <p className="text-xs font-semibold tracking-[.25em] text-white/85 uppercase">Agence Foncière Industrielle</p>
            <p className="text-sm text-white/95">Ministère de l'Industrie, des Mines et de l'Énergie</p>
          </div>
        </div>
        <div className="lg:mt-auto">
          <h1 className="text-3xl font-bold tracking-tight lg:text-5xl">Marchés publics</h1>
          <Tricolore className="mt-4" />
          <p className="mt-4 max-w-md text-base text-white/95 lg:text-lg">Vos tableaux de bord et Dali, votre conseiller des marchés : il explique chaque chiffre et prépare ; une personne habilitée décide.</p>
        </div>
        <motion.img src={DALI_CORPS} alt="Dali, conseiller des marchés de l'AFI" initial={{ opacity: 0, x: 30 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.5, delay: 0.2 }}
          className="pointer-events-none absolute end-6 bottom-0 hidden h-[70%] max-h-[620px] w-auto drop-shadow-2xl xl:block" />
        <ul className="relative z-10 hidden max-w-md gap-3 sm:grid lg:mb-auto xl:hidden">
          {PANNEAUX.map((c, i) => (
            <motion.li key={c.titre} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, delay: 0.08 * i, ease: [0.2, 0.8, 0.2, 1] }}
              className="flex gap-3.5 rounded-2xl border border-white/15 bg-white/10 p-4 backdrop-blur-sm">
              <span className={`grid size-10 shrink-0 place-items-center rounded-xl text-white ${c.pastille}`}>{c.icon}</span>
              <div><h2 className="font-semibold">{c.titre}</h2><p className="mt-0.5 text-sm text-white/90">{c.texte}</p></div>
            </motion.li>
          ))}
        </ul>
      </section>
      <div className="flex flex-col items-center justify-center gap-6 bg-bg px-4 py-10">
        <motion.form initial={{ opacity: 0, y: 12, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}
          onSubmit={submit} className="w-full max-w-md rounded-3xl border border-line bg-surface p-8 shadow-xl sm:p-10">
          <img src="/static/brand/logo-afi.png" alt="Agence Foncière Industrielle" className="h-16 w-auto rounded-lg bg-white p-1" />
          <h2 className="mt-6 text-3xl font-bold text-bleu-fonce dark:text-ink">Connexion</h2>
          <p className="mt-1.5 text-sm text-muted">Choisissez votre compte pour accéder à votre espace.</p>
          <label htmlFor="login-user" className="mt-7 block text-sm font-semibold">Compte</label>
          <div className="relative mt-1.5">
            <UserIcon aria-hidden className="pointer-events-none absolute start-3.5 top-1/2 size-[18px] -translate-y-1/2 text-muted" />
            <select id="login-user" value={uid} onChange={(e) => setUid(e.target.value)} required
              className="w-full appearance-none rounded-xl border border-line-strong bg-surface py-3 ps-11 pe-3 text-sm focus:border-accent focus:ring-2 focus:ring-accent/30 focus:outline-none">
              {users.map((u) => <option key={u.id} value={u.id}>{u.libelle.replace(/\s*\(FICTIF[^)]*\)/i, "")}{u.roles.length ? "" : " (aucun rôle)"}</option>)}
            </select>
          </div>
          <label htmlFor="login-mdp" className="mt-5 block text-sm font-semibold">Mot de passe</label>
          <div className="relative mt-1.5">
            <Lock aria-hidden className="pointer-events-none absolute start-3.5 top-1/2 size-[18px] -translate-y-1/2 text-muted" />
            <input id="login-mdp" type={voir ? "text" : "password"} autoComplete="current-password" required value={mdp} onChange={(e) => setMdp(e.target.value)}
              className="w-full rounded-xl border border-line-strong bg-surface-2 py-3 ps-11 pe-11 text-sm focus:border-accent focus:ring-2 focus:ring-accent/30 focus:outline-none" />
            <button type="button" onClick={() => setVoir(!voir)} aria-label={voir ? "Masquer le mot de passe" : "Afficher le mot de passe"} aria-pressed={voir}
              className="absolute end-1.5 top-1/2 -translate-y-1/2 rounded-lg p-2 text-muted hover:text-ink">
              {voir ? <EyeOff aria-hidden className="size-[18px]" /> : <Eye aria-hidden className="size-[18px]" />}
            </button>
          </div>
          {err && <p role="alert" className="mt-3 text-sm text-danger">{err}</p>}
          <button type="submit" disabled={busy || !uid} className="mt-7 flex w-full items-center justify-center gap-2 rounded-xl bg-accent px-3 py-3 font-semibold text-accent-ink hover:opacity-90 disabled:opacity-50">
            {busy ? <Loader2 aria-hidden className="size-[18px] animate-spin" /> : <LogIn aria-hidden className="size-[18px]" />} Se connecter
          </button>
        </motion.form>
        <p className="flex max-w-md items-start gap-2 text-xs text-muted">
          <ShieldCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-ok" /> Session protégée : cookie HttpOnly, nombre d'essais limité.
        </p>
      </div>
    </main>
  );
}
