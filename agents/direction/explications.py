"""Explications des tableaux de bord (boutons « Demander à Dali »).

Tout chiffre vient d'un outil N1 (compute_kpi, list_pending_decisions, search_markets, list_physical_progress) ;
le texte ne fait que le présenter. Rien n'est décidé ni qualifié : l'écart avancement / délai est descriptif.
"""

import re
from decimal import Decimal
from typing import Any

from core.schemas import A_CONFIRMER, Element, Etiquette

KPI = re.compile(r"\bK(?:0[1-9]|10)\b", re.I)
DECISIONS = re.compile(r"d[ée]cisions?\s+(?:(?:qui\s+)?(?:sont|restent)\s+)?(?:en\s+attente|attendues?|[àa]\s+prendre)|"
                       r"demandes?\s+(?:(?:qui\s+)?sont\s+)?en\s+attente|"
                       r"qu.est-ce qui (?:m.)?attend|pending decisions?|القرارات (?:المعلقة|المنتظرة)", re.I)
AVANCEMENT_GLOBAL = re.compile(r"avancement (?:physique )?(?:des|de mes|de tous les) (?:march[ée]s|chantiers)|"
                               r"(?:march[ée]s|chantiers) en ex[ée]cution|progress of (?:the )?(?:contracts|works)", re.I)

ROLES = {"service_marches": "service des marchés", "acheteur_public": "acheteur public", "direction_technique": "direction technique",
         "direction_financiere": "direction financière", "direction_generale": "direction générale",
         "membre_commission": "commission des marchés", "secretariat_permanent": "secrétariat permanent",
         "admin_juridique": "administration juridique"}
PHASES = {"programmation": "programmation", "preparation": "préparation", "publication": "publication", "ouverture": "ouverture des plis",
          "evaluation": "évaluation des offres", "execution": "exécution", "reglement_definitif": "règlement définitif"}


def _nombre(v: Any) -> str:
    """Affichage lisible d'un nombre (séparateur de milliers, au plus 3 décimales) ; texte inchangé sinon."""
    try:
        d = Decimal(str(v))
    except Exception:
        return str(v)
    entier = d == d.to_integral_value()
    s = f"{d:,.0f}" if entier else f"{d:,.3f}".rstrip("0").rstrip(".")
    return s.replace(",", " ").replace(".", ",")


def _valeur(v: Any, unite: str) -> str:
    if v is None:
        return f"{A_CONFIRMER} (aucune donnée)"
    if isinstance(v, dict):
        return " ; ".join(f"{PHASES.get(k, k)} : {_nombre(x)}" for k, x in v.items()) + f" ({unite})"
    return f"{_nombre(v)} {unite}"


def _element(e: Any) -> str:
    if not isinstance(e, dict):
        return f"- {e}"
    mid = e.get("marche_id")
    reste = {k: v for k, v in e.items() if k != "marche_id" and v not in (None, "", [])}
    def val(k: str, v: Any) -> str:
        if isinstance(v, list):
            return ", ".join(map(str, v))
        return PHASES.get(v, v) if k == "phase" else _nombre(v)

    corps = " ; ".join(f"{k.replace('_', ' ')} : {val(k, v)}" for k, v in reste.items())
    return f"- **{mid}** : {corps}" if mid else f"- {corps}"


def indicateur(agent, session, p, out, code: str, lang: str) -> None:
    out.intention, out.agent, out.etiquette = "explication_indicateur", "direction", Etiquette.interne
    r = agent.call(session, p, out, "compute_kpi", {"indicateurs": [code]})
    if r.statut != "ok" or not (r.donnees or {}).get("indicateurs"):
        out.reponse = f"L'indicateur {code} n'est pas disponible : {r.message or 'aucune donnée'}."
        return
    data = r.donnees
    k = data["indicateurs"][0]
    lignes = [f"**{k['code']} · {k['libelle']} : {_valeur(k['valeur'], k['unite'])}**",
              f"Ce que mesure l'indicateur : {k['formule']}.",
              f"Périmètre : {k['perimetre']}, au {data.get('date_calcul', A_CONFIRMER)}."]
    elements = k.get("elements") or []
    if elements:
        lignes.append("**Ce qui compose ce chiffre**")
        lignes.extend(_element(e) for e in elements[:12])
        if len(elements) > 12:
            lignes.append(f"- … et {len(elements) - 12} autre(s).")
    else:
        lignes.append("Aucun élément ne compose ce chiffre aujourd'hui dans votre périmètre.")
    out.reponse = "\n\n".join(lignes[:3]) + ("\n\n" + "\n".join(lignes[3:]) if lignes[3:] else "")
    out.calculs.append({"titre": f"Calcul de {k['code']}", "etapes": [k["formule"], *(k.get("calcul") or [])],
                        "resultat": _valeur(k["valeur"], k["unite"])})
    out.elements = [Element(texte=f"Valeur calculée à partir des données de l'AFI ({k['perimetre']}).", etiquette=Etiquette.interne),
                    Element(texte="Définition de l'indicateur proposée par l'agent, à valider par l'AFI.", etiquette=Etiquette.recommandation)]
    out.avertissements.extend(k.get("avertissements") or [])


def decisions(agent, session, p, out, lang: str) -> None:
    out.intention, out.agent, out.etiquette = "decisions_en_attente", "direction", Etiquette.interne
    r = agent.call(session, p, out, "list_pending_decisions", {})
    if r.statut != "ok":
        out.reponse = f"Décisions en attente indisponibles : {r.message}"
        return
    items = (r.donnees or {}).get("elements") or []
    moi = sum(1 for i in items if i.get("pour") == "action")
    if not items:
        out.reponse = "Aucune décision n'est en attente dans votre périmètre."
        return
    tete = f"**{len(items)} décision(s) attendent une personne habilitée**" + (f", dont **{moi} à traiter par vous**." if moi else ".")
    lignes = []
    for i in items:
        qui = ", ".join(ROLES.get(x.strip(), x.strip()) for x in str(i.get("qui_decide") or A_CONFIRMER).split(","))
        quand = f" (depuis le {i['depuis']})" if i.get("depuis") else ""
        marque = " · **à vous**" if i.get("pour") == "action" else ""
        lignes.append(f"- **{i.get('marche_id') or 'hors marché'}** : {i.get('objet')} → {qui}{quand}{marque}")
    out.reponse = tete + "\n\n" + "\n".join(lignes) + "\n\nL'agent liste ces décisions ; il ne les prend pas à votre place."
    out.avertissements.extend((r.donnees or {}).get("avertissements") or [])


def avancement(agent, session, p, out, lang: str) -> None:
    out.intention, out.agent, out.etiquette = "avancement_global", "execution", Etiquette.interne
    rm = agent.call(session, p, out, "search_markets", {"phase": "execution"})
    if rm.statut != "ok":
        out.reponse = rm.message
        return
    lignes, sans = [], []
    for m in rm.donnees.get("marches", []):
        rp = agent.call(session, p, out, "list_physical_progress", {"marche_id": m["id"]})
        pts = (((rp.donnees or {}).get("evolution") or {}).get("points") or []) if rp.statut == "ok" else []
        if not pts:
            sans.append(m["id"])
            continue
        x = pts[-1]
        lignes.append((m, x))
    if not lignes:
        out.reponse = "Aucun relevé d'avancement physique n'est enregistré pour les marchés en exécution de votre périmètre."
        return

    def ecart(t):
        v = t[1].get("ecart_avancement_temps_pct_points")
        return Decimal(str(v)) if v is not None else Decimal(999)

    lignes.sort(key=ecart)
    m0, x0 = lignes[0]
    tete = f"**{len(lignes)} chantier(s) suivi(s).**"
    if x0.get("ecart_avancement_temps_pct_points") is not None and ecart(lignes[0]) < 0:
        tete += (f" L'écart le plus marqué concerne **{m0['id']}** : {_nombre(x0['avancement_pct'])} % réalisé pour "
                 f"{_nombre(x0['temps_ecoule_pct'])} % du délai écoulé ({_nombre(x0['ecart_avancement_temps_pct_points'])} points).")
    table = ["| Marché | Avancement | Délai écoulé | Écart (pts) | Échéance |", "|---|---|---|---|---|"]
    for m, x in lignes:
        te = f"{_nombre(x['temps_ecoule_pct'])} %" if x.get("temps_ecoule_pct") is not None else "n.d."
        ec = _nombre(x["ecart_avancement_temps_pct_points"]) if x.get("ecart_avancement_temps_pct_points") is not None else "n.d."
        table.append(f"| {m['id']} | {_nombre(x['avancement_pct'])} % | {te} | {ec} | {x.get('d07_echeance') or 'n.d.'} |")
    out.suivi_physique = None  # synthèse multi-marchés : pas de courbe d'un seul marché
    out.reponse = tete + "\n\n" + "\n".join(table)
    if sans:
        out.informations_manquantes.append("Aucun relevé enregistré pour : " + ", ".join(sans) + ".")
    out.calculs.append({"titre": "Écart avancement / délai", "etapes": [
        "délai écoulé (%) = jours écoulés depuis l'ordre de service ÷ durée contractuelle D07 (prorogations incluses)",
        "écart = avancement déclaré − délai écoulé, en points de pourcentage"], "resultat": "classement de l'écart le plus négatif au plus positif"})
    out.avertissements.append("Avancement déclaré, non vérifié ; l'écart est descriptif : il ne qualifie ni retard ni responsabilité.")


def route(engine, session, p, out, msg: str, ctx: dict, lang: str) -> bool:
    """Questions posées depuis un tableau de bord ; True si traitée."""
    low = msg.lower()
    if (k := KPI.search(msg)) and re.search(r"expli|indicateur|kpi|signifi|calcul|what|ماذا|اشرح", low):
        indicateur(engine.direction, session, p, out, k.group(0).upper(), lang)
        return True
    if DECISIONS.search(low):
        decisions(engine.direction, session, p, out, lang)
        return True
    if AVANCEMENT_GLOBAL.search(low) and not ctx.get("marche_id"):
        avancement(engine.execution, session, p, out, lang)
        return True
    return False
