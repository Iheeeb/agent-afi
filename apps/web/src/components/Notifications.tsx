// Notifications : seulement l'urgent pour la personne connectée (approbations, demandes qui lui sont adressées,
// échéances dépassées ou proches dont elle est responsable). Jamais une copie du tableau de bord.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, Bell, CheckCheck, ClipboardCheck, Hourglass, Inbox } from "lucide-react";
import type { Alerte, Decision, Me, Tableau, ValidationInboxItem } from "../api";
import { decrire, personne } from "./Demande";
import * as F from "../lib/format";

// Les rôles de pilotage voient toutes les échéances de leur périmètre ; les autres, celles dont ils sont responsables.
const PILOTAGE = ["direction_generale", "service_marches"];
const URGENT = ["depassement", "echeance", "imminente"];
const CODES: Record<string, string> = { D07: "Fin des travaux" };

export type Urgences = { validations: ValidationInboxItem[]; demandes: Decision[]; echeances: Alerte[]; total: number };

export function urgences(me: Me, tableau: Tableau | null, validations: ValidationInboxItem[]): Urgences {
  const v = validations.filter((x) => x.statut === "en_attente" && x.peut_valider);
  const demandes = (tableau?.donnees.decisions ?? []).filter((d) => d.type === "demande" && d.pour === "action");
  const pilote = me.roles.some((r) => PILOTAGE.includes(r));
  const echeances = (tableau?.donnees.alertes ?? [])
    .filter((a) => URGENT.includes(a.niveau) && (pilote || (a.responsable_role && me.roles.includes(a.responsable_role))))
    .sort((a, b) => a.jours_restants - b.jours_restants);
  return { validations: v, demandes, echeances, total: v.length + demandes.length + echeances.length };
}

function Groupe({ titre, icon, children }: { titre: string; icon: ReactNode; children: ReactNode }) {
  return (
    <section className="py-2">
      <h3 className="flex items-center gap-1.5 px-4 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{icon}{titre}</h3>
      <ul>{children}</ul>
    </section>
  );
}

function Ligne({ onClick, pastille, titre, sous, droite }: { onClick: () => void; pastille: string; titre: string; sous: string; droite?: ReactNode }) {
  return (
    <li>
      <button type="button" onClick={onClick} className="flex w-full items-start gap-3 px-4 py-2.5 text-start hover:bg-surface-2">
        <span aria-hidden className="mt-1.5 size-2 shrink-0 rounded-full" style={{ background: pastille }} />
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2 block text-sm">{titre}</span>
          <span className="block truncate text-xs text-muted">{sous}</span>
        </span>
        {droite}
      </button>
    </li>
  );
}

export function Notifications({ u, onOpenMarche, onValidations }: {
  u: Urgences; onOpenMarche: (id: string) => void; onValidations: () => void;
}) {
  const [ouvert, setOuvert] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ouvert) return;
    const clic = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOuvert(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOuvert(false); };
    document.addEventListener("mousedown", clic); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", clic); document.removeEventListener("keydown", esc); };
  }, [ouvert]);
  const aller = (f: () => void) => { setOuvert(false); f(); };

  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOuvert(!ouvert)} aria-expanded={ouvert} aria-haspopup="dialog"
        aria-label={u.total ? `${u.total} notification(s) urgente(s)` : "Aucune notification urgente"} title="Notifications"
        className={`relative rounded-lg p-2 hover:bg-surface-3 ${ouvert ? "bg-surface-3 text-ink" : "text-muted"}`}>
        <Bell aria-hidden className="size-5" />
        {u.total > 0 && <span className="absolute end-1 top-1 grid min-w-4 place-items-center rounded-full bg-orange px-1 text-[10px] font-bold text-white">{u.total}</span>}
      </button>
      {ouvert && (
        <div role="dialog" aria-label="Notifications urgentes"
          className="absolute end-0 top-full z-50 mt-2 w-[min(24rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-line bg-surface shadow-xl">
          <header className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="font-semibold">Urgent</h2>
            <span className="text-xs text-muted">{u.total ? `${u.total} élément${u.total > 1 ? "s" : ""}` : ""}</span>
          </header>
          <div className="max-h-[70vh] divide-y divide-line overflow-y-auto">
            {!u.total && (
              <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
                <CheckCheck aria-hidden className="size-8 text-ok" />
                <p className="font-medium">Rien d'urgent</p>
                <p className="text-sm text-muted">Aucune approbation, demande ou échéance ne vous attend.</p>
              </div>
            )}
            {!!u.validations.length && (
              <Groupe titre="À approuver" icon={<ClipboardCheck aria-hidden className="size-3.5" />}>
                {u.validations.map((v) => (
                  <Ligne key={v.validation_id} onClick={() => aller(onValidations)} pastille="#CE651B"
                    titre={decrire(v.outil, v.apercu).titre}
                    sous={`Demandé par ${personne(v.demande_par)}${decrire(v.outil, v.apercu).marche ? ` · ${decrire(v.outil, v.apercu).marche}` : ""}`} />
                ))}
              </Groupe>
            )}
            {!!u.demandes.length && (
              <Groupe titre="Demandes qui vous sont adressées" icon={<Inbox aria-hidden className="size-3.5" />}>
                {u.demandes.map((d) => (
                  <Ligne key={`${d.type}-${d.id}`} onClick={() => aller(() => d.marche_id && onOpenMarche(d.marche_id))} pastille="#F39200"
                    titre={d.objet} sous={`${d.marche_id ?? "Hors marché"}${d.depuis ? ` · depuis le ${F.date(d.depuis)}` : ""}`} />
                ))}
              </Groupe>
            )}
            {!!u.echeances.length && (
              <Groupe titre="Échéances" icon={<AlertTriangle aria-hidden className="size-3.5" />}>
                {u.echeances.map((a, i) => (
                  <Ligne key={i} onClick={() => aller(() => onOpenMarche(a.marche_id))} pastille={a.jours_restants < 0 ? "#E94E1B" : "#CE651B"}
                    titre={`${a.marche_id} · ${CODES[a.code] ?? a.intitule.replace(/^D\d+\s*/, "")}`}
                    sous={`${a.jours_restants < 0 ? "Dépassée" : "Échéance"} le ${F.date(a.echeance)}`}
                    droite={<span className={`shrink-0 text-sm font-bold tabular-nums ${a.jours_restants < 0 ? "text-danger" : "text-warn"}`}>
                      {a.jours_restants < 0 ? `+${-a.jours_restants} j` : <><Hourglass aria-hidden className="me-0.5 inline size-3.5" />J-{a.jours_restants}</>}</span>} />
                ))}
              </Groupe>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
