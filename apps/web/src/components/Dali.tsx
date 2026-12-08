// Dali : conseiller des marchés de l'AFI (avatar, panneau de conversation, bouton flottant).
import { useEffect, useState, type RefObject } from "react";
import { motion } from "framer-motion";
import { History, Maximize2, Minimize2, Plus, Sparkles, X } from "lucide-react";
import { type Conv, type Me, type Validation, type ValidationResult } from "../api";
import { BotMessage } from "./Message";
import { Composer } from "./Composer";
import { Sidebar } from "./Sidebar";
import { Markdown } from "../markdown";

const BASE = import.meta.env.BASE_URL;
export const DALI_TETE = `${BASE}dali/dali-tete.png`;
export const DALI_CORPS = `${BASE}dali/dali.png`;

export type EtatDali = "pret" | "reflechit" | "secours" | "hors_ligne";

export function DaliAvatar({ etat = "pret", size = 44 }: { etat?: EtatDali; size?: number }) {
  const anneau = etat === "reflechit" ? "dali-anneau-actif" : etat === "secours" ? "dali-anneau-secours" : etat === "hors_ligne" ? "dali-anneau-off" : "dali-anneau";
  return (
    <span className={`relative inline-grid shrink-0 place-items-center rounded-full p-[3px] ${anneau}`} style={{ width: size, height: size }}>
      <img src={DALI_TETE} alt="" className="size-full rounded-full bg-gradient-to-b from-[#dbeefa] to-white object-cover" />
      <span aria-hidden className={`absolute end-0 bottom-0 size-3 rounded-full border-2 border-surface ${etat === "hors_ligne" ? "bg-line-strong" : etat === "secours" ? "bg-orange-brule" : "bg-vert"}`} />
    </span>
  );
}

const LIBELLE_ETAT: Record<EtatDali, string> = {
  pret: "En ligne · conseiller des marchés", reflechit: "Analyse en cours…", secours: "Réponses vérifiées par le code", hors_ligne: "Serveur injoignable",
};

export function DaliLauncher({ onOpen, attente }: { onOpen: () => void; attente: number }) {
  return (
    <motion.button type="button" onClick={onOpen} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}
      className="fixed end-4 bottom-20 z-30 flex items-center gap-3 rounded-full border border-line bg-surface py-2 ps-2 pe-5 shadow-xl transition-transform hover:-translate-y-0.5 md:bottom-6 md:end-6">
      <DaliAvatar size={48} />
      <span className="text-start leading-tight">
        <span className="block font-semibold text-bleu-fonce dark:text-ink">Demander à Dali</span>
        <span className="block text-xs text-muted">Conseiller des marchés de l'AFI</span>
      </span>
      {attente > 0 && <span className="absolute -top-1 end-2 grid min-w-5 place-items-center rounded-full bg-orange px-1.5 text-[11px] font-bold text-white">{attente}</span>}
    </motion.button>
  );
}

type Props = {
  me: Me; convs: Conv[]; current: Conv | null; busy: boolean; etat: EtatDali; suggestions: string[];
  expanded: boolean; onExpand: (v: boolean) => void; onClose: () => void;
  send: (t: string) => Promise<boolean>; upload: (f: File) => void; ouvrir: (c: Conv) => void; nouvelle: () => void;
  renommer: (c: Conv, t: string) => void; supprimer: (c: Conv) => void;
  voix: { locale: boolean; max: number }; notify: (m: string) => void; inputRef: RefObject<HTMLTextAreaElement | null>;
  onValidationResult: (v: Validation, r: ValidationResult) => void;
};

export function DaliPanel(p: Props) {
  const [historique, setHistorique] = useState(false);
  const nb = p.current?.messages?.length ?? 0;
  useEffect(() => { // début de la dernière réponse visible (les réponses ont des blocs)
    const last = document.querySelector("#dali-fil [data-last]");
    last?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  }, [nb, p.busy]);
  useEffect(() => { setHistorique(false); }, [p.current?.id]);

  return (
    <section aria-label="Dali, conseiller des marchés" className="flex h-full min-h-0 flex-col bg-bg">
      <header className="flex shrink-0 items-center gap-3 border-b border-line bg-surface px-4 py-3">
        <DaliAvatar etat={p.etat} size={46} />
        <div className="min-w-0 flex-1 leading-tight">
          <h2 className="text-lg font-bold text-bleu-fonce dark:text-ink">Dali</h2>
          <p className="truncate text-xs text-muted" aria-live="polite">{LIBELLE_ETAT[p.etat]}</p>
        </div>
        <button type="button" onClick={() => setHistorique((h) => !h)} aria-pressed={historique} aria-label="Historique des conversations" title="Historique"
          className={`rounded-lg p-2 hover:bg-surface-3 ${historique ? "bg-accent-soft text-accent" : "text-muted"}`}><History aria-hidden className="size-[18px]" /></button>
        <button type="button" onClick={p.nouvelle} aria-label="Nouvelle conversation" title="Nouvelle conversation"
          className="rounded-lg p-2 text-muted hover:bg-surface-3"><Plus aria-hidden className="size-[18px]" /></button>
        <button type="button" onClick={() => p.onExpand(!p.expanded)} aria-label={p.expanded ? "Réduire" : "Agrandir"} title={p.expanded ? "Réduire" : "Agrandir"}
          className="hidden rounded-lg p-2 text-muted hover:bg-surface-3 md:block">
          {p.expanded ? <Minimize2 aria-hidden className="size-[18px]" /> : <Maximize2 aria-hidden className="size-[18px]" />}
        </button>
        <button type="button" onClick={p.onClose} aria-label="Fermer Dali" title="Fermer" className="rounded-lg p-2 text-muted hover:bg-surface-3"><X aria-hidden className="size-[18px]" /></button>
      </header>

      {historique ? (
        <div className="min-h-0 flex-1 overflow-hidden bg-surface">
          <Sidebar convs={p.convs} currentId={p.current?.id ?? null} onOpen={p.ouvrir} onNew={() => { p.nouvelle(); setHistorique(false); }}
            onRename={p.renommer} onDelete={p.supprimer} />
        </div>
      ) : (
        <div id="dali-fil" className="min-h-0 flex-1 overflow-y-auto" aria-live="polite">
          {!p.current?.messages?.length ? (
            <div className="px-4 py-5">
              <div className="flex items-end gap-3">
                <img src={DALI_CORPS} alt="Dali, conseiller des marchés de l'AFI" className="h-56 w-auto shrink-0 drop-shadow-xl" />
                <div className="mb-10 rounded-2xl rounded-es-sm border border-line bg-surface px-4 py-3 shadow-sm">
                  <p className="font-semibold text-bleu-fonce dark:text-ink">Bonjour 👋</p>
                  <p className="mt-1 text-sm text-muted">Je suis Dali. Je lis vos tableaux de bord, les marchés et les textes, et je vous explique chaque chiffre avec sa source.</p>
                </div>
              </div>
              <p className="mt-4 mb-2 flex items-center gap-1.5 text-xs font-semibold tracking-wide text-muted uppercase"><Sparkles aria-hidden className="size-3.5" /> Suggestions</p>
              <ul className="space-y-2">
                {p.suggestions.map((q) => (
                  <li key={q}><button type="button" disabled={p.busy} onClick={() => p.send(q)}
                    className="w-full rounded-xl border border-line bg-surface px-3.5 py-2.5 text-start text-sm font-medium text-bleu-fonce transition-[border-color,background-color,transform] hover:-translate-y-0.5 hover:border-accent hover:bg-accent-soft disabled:opacity-50 motion-reduce:hover:translate-y-0 dark:text-accent">{q}</button></li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="space-y-4 px-3 py-4">
              {p.current.messages.map((m, i) => {
                const last = i === p.current!.messages!.length - 1;
                return m.role === "user" ? (
                  <motion.div key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex justify-end" data-last={last && !p.busy ? "" : undefined}>
                    <div dir="auto" className="max-w-[88%] rounded-2xl rounded-ee-sm bg-accent px-4 py-2.5 text-accent-ink shadow-sm"><Markdown src={m.contenu} /></div>
                  </motion.div>
                ) : (
                  <div key={i} className="flex items-start gap-2" data-last={last ? "" : undefined}>
                    <span className="mt-1 hidden sm:block"><DaliAvatar size={30} /></span>
                    <div className="min-w-0 flex-1"><BotMessage r={m.data} me={p.me} onValidationResult={p.onValidationResult} /></div>
                  </div>
                );
              })}
              {p.busy && (
                <div data-last="" className="flex items-start gap-2" role="status">
                  <DaliAvatar etat="reflechit" size={30} />
                  <div className="rounded-2xl border border-line bg-surface px-4 py-3">
                    <span className="flex gap-1" aria-label="Dali réfléchit">
                      {[0, 1, 2].map((i) => <span key={i} className="size-2 animate-bounce rounded-full bg-accent" style={{ animationDelay: `${i * 0.15}s` }} />)}
                    </span>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
      <div className="shrink-0 pt-2">
        <Composer busy={p.busy} onSend={p.send} onFile={p.upload} maxSec={p.voix.max} voixLocale={p.voix.locale} notify={p.notify} inputRef={p.inputRef} />
      </div>
    </section>
  );
}
