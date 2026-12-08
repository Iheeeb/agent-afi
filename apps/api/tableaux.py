"""Tableaux de bord par rôle (lecture seule).

Chaque chiffre vient d'un outil N1 appelé par le registre (droits vérifiés, appel journalisé), jamais du LLM.
Le profil (titre et ordre des blocs) dépend du rôle ; les données dépendent des droits (directions, confidentialité).
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.main import _registry, current_user, get_session
from core.context import Principal
from core.models import PaymentEvent
from security.guard import CallContext
from tools.markets.service import search_markets

router = APIRouter()

PASSATION = ("programmation", "preparation", "publication", "ouverture", "evaluation")

# Profil de chaque rôle : titre, sous-titre et blocs affichés (dans l'ordre).
PROFILS: dict[str, dict[str, Any]] = {
    "service_marches": {"titre": "Service des marchés", "sous_titre": "Préparer les marchés, suivre les délais et valider les décisions",
                        "blocs": ["chiffres", "decisions", "alertes", "phases", "avancement", "marches"]},
    "direction_technique": {"titre": "Direction technique", "sous_titre": "Avancement des chantiers et respect des délais",
                            "blocs": ["chiffres", "avancement", "alertes", "decisions", "marches"]},
    "direction_financiere": {"titre": "Direction financière", "sous_titre": "Factures (décomptes), paiements et pénalités",
                             "blocs": ["chiffres", "paiements", "decisions", "alertes", "marches"]},
    "direction_generale": {"titre": "Direction générale", "sous_titre": "Vue d'ensemble des marchés de l'AFI (lecture seule)",
                           "blocs": ["chiffres", "phases", "alertes", "avancement", "decisions", "paiements", "marches"]},
    "membre_commission": {"titre": "Commission des marchés", "sous_titre": "Appels d'offres en cours, séances et examen des offres",
                          "blocs": ["chiffres", "passation", "decisions", "alertes", "marches"]},
}
# Rôles regroupés : ils ouvrent l'espace de leur groupe.
ALIAS = {"acheteur_public": "service_marches", "admin_juridique": "service_marches", "secretariat_permanent": "membre_commission"}
# Indicateurs mis en avant (cartes) selon l'espace.
CARTES: dict[str, list[str]] = {
    "service_marches": ["K08", "marches", "K05", "K06"],
    "direction_technique": ["execution", "avancement_moyen", "K05", "K06"],
    "direction_financiere": ["montant", "K07", "K06", "decomptes_en_cours"],
    "direction_generale": ["marches", "montant", "K05", "K08"],
    "membre_commission": ["passation", "evaluation", "K08", "marches"],
}


def _ok(session: Session, p: Principal, agent: str, outil: str, params: dict | None = None) -> dict | None:
    r = _registry.call(CallContext(session, p, agent), outil, params or {})
    return r.donnees if r.statut == "ok" else None


def _montant(m: dict) -> Decimal:
    c = m.get("contrat") or {}
    v = c.get("montant_marche_ttc") or m.get("montant_estime_ttc") or 0
    return Decimal(str(v))


def _resume(m: dict) -> dict:
    c = m.get("contrat") or {}
    return {"id": m["id"], "objet": m["objet"], "nature": m.get("nature"), "phase": m.get("phase"), "direction": m.get("direction"),
            "procedure": m.get("procedure"), "montant_ttc": str(_montant(m)), "montant_contractuel": bool(c.get("montant_marche_ttc")),
            "titulaire": c.get("titulaire"), "date_limite_offres": m.get("date_limite_offres"),
            "date_ordre_service": c.get("date_ordre_service_commencement")}


def _profil(p: Principal) -> tuple[str | None, dict]:
    roles = [ALIAS.get(r, r) for r in p.roles]
    role = next((r for r in PROFILS if r in roles), None)
    return role, PROFILS.get(role, {"titre": "Espace personnel", "sous_titre": "Aucun tableau de bord n'est associé à votre rôle.", "blocs": []})


def _avancement(session: Session, p: Principal, marches: list[dict]) -> list[dict]:
    out = []
    for m in marches:
        if m.get("phase") != "execution":
            continue
        d = _ok(session, p, "execution", "list_physical_progress", {"marche_id": m["id"]})
        pts = ((d or {}).get("evolution") or {}).get("points") or []
        last = pts[-1] if pts else None
        out.append({**_resume(m),
                    "avancement_pct": last and last["avancement_pct"], "date_releve": last and last["date_releve"],
                    "temps_ecoule_pct": last and last.get("temps_ecoule_pct"),
                    "ecart_pct_points": last and last.get("ecart_avancement_temps_pct_points"),
                    "echeance": last and last.get("d07_echeance"),
                    "comparaison_indisponible": last and last.get("motif_comparaison_indisponible"),
                    "serie": [{"date": x["date_releve"], "pct": x["avancement_pct"]} for x in pts]})
    return out


def _paiements(session: Session, ids: set[str]) -> list[dict]:
    """Décomptes des marchés visibles : dernière étape atteinte (suivi seulement)."""
    if not ids:
        return []
    rows = session.scalars(select(PaymentEvent).where(PaymentEvent.market_id.in_(ids)).order_by(PaymentEvent.date_etape, PaymentEvent.id))
    par: dict[tuple, list[PaymentEvent]] = defaultdict(list)
    for e in rows:
        par[(e.market_id, e.decompte)].append(e)
    out = []
    for (mid, dec), evs in par.items():
        dern = evs[-1]
        etapes = {e.etape: e.date_etape for e in evs}
        jours = (etapes["mandatement"] - etapes["constatation"]).days if {"constatation", "mandatement"} <= set(etapes) else None
        out.append({"marche_id": mid, "decompte": dec, "etape": dern.etape, "date": dern.date_etape.isoformat(),
                    "montant": str(dern.montant) if dern.montant is not None else None,
                    "jours_constatation_mandatement": jours,
                    "en_attente_depuis": (date.today() - dern.date_etape).days if dern.etape != "paiement" else None})
    out.sort(key=lambda x: (x["etape"] == "paiement", x["date"]))
    return out


@router.get("/api/tableau")
def tableau(session: Session = Depends(get_session), p: Principal = Depends(current_user)) -> dict:
    role, profil = _profil(p)
    if not profil["blocs"]:
        return {"role": role, "profil": profil, "cartes": [], "donnees": {}}
    marches = ((_ok(session, p, "direction", "search_markets") or {}).get("marches")) or []
    kpi = {k["code"]: k for k in ((_ok(session, p, "direction", "compute_kpi") or {}).get("indicateurs") or [])}
    alertes = (_ok(session, p, "direction", "compute_alerts") or {}).get("donnees") or {}
    decisions = _ok(session, p, "direction", "list_pending_decisions") or {}
    avancement = _avancement(session, p, marches) if {"avancement", "chiffres"} & set(profil["blocs"]) else []
    paiements = _paiements(session, {m["id"] for m in marches}) if {"paiements", "chiffres"} & set(profil["blocs"]) else []

    total = sum((_montant(m) for m in marches), Decimal(0))
    pcts = [Decimal(str(a["avancement_pct"])) for a in avancement if a["avancement_pct"] is not None]
    synth = {
        "marches": {"libelle": "Marchés suivis", "valeur": len(marches), "unite": "marchés", "question": "Présente les marchés les plus critiques."},
        "montant": {"libelle": "Montant total suivi", "valeur": str(total), "unite": "DT TTC", "question": "Explique l'indicateur K02."},
        "execution": {"libelle": "Chantiers en exécution", "valeur": len(avancement), "unite": "marchés", "question": "Explique l'avancement physique des marchés en exécution."},
        "avancement_moyen": {"libelle": "Avancement physique moyen", "valeur": str(round(sum(pcts) / len(pcts), 1)) if pcts else None, "unite": "%",
                             "question": "Explique l'avancement physique des marchés en exécution."},
        "passation": {"libelle": "Dossiers en passation", "valeur": sum(1 for m in marches if m.get("phase") in PASSATION), "unite": "marchés",
                      "question": "Explique l'indicateur K01."},
        "evaluation": {"libelle": "Offres en évaluation", "valeur": sum(1 for m in marches if m.get("phase") == "evaluation"), "unite": "marchés",
                       "question": "Explique l'indicateur K01."},
        "decomptes_en_cours": {"libelle": "Décomptes non payés", "valeur": sum(1 for x in paiements if x["etape"] != "paiement"), "unite": "décomptes",
                               "question": "Explique l'indicateur K07."},
    }
    cartes = []
    for code in CARTES.get(role, []):
        if code in synth:
            cartes.append({"code": code, **synth[code]})
        elif code in kpi:
            k = kpi[code]
            cartes.append({"code": code, "libelle": k["libelle"], "valeur": k["valeur"], "unite": k["unite"], "formule": k["formule"],
                           "question": f"Explique l'indicateur {code}."})
    return {
        "role": role, "profil": profil, "date_calcul": date.today().isoformat(), "cartes": cartes,
        "donnees": {
            "marches": [_resume(m) for m in marches],
            "indicateurs": list(kpi.values()),
            "alertes": alertes.get("alertes", []), "alertes_compte": alertes.get("compte", {}),
            "decisions": decisions.get("elements", []),
            "avancement": avancement,
            "paiements": paiements,
        },
    }


@router.get("/api/marches/{marche_id}")
def fiche_marche(marche_id: str, session: Session = Depends(get_session), p: Principal = Depends(current_user)) -> dict:
    m = _ok(session, p, "direction", "get_market", {"marche_id": marche_id})
    if not m:
        raise HTTPException(404, "Marché introuvable ou non autorisé.")
    m = m.get("marche", m)
    av = _avancement(session, p, [m])
    alertes = (_ok(session, p, "direction", "compute_alerts", {"marche_id": marche_id}) or {}).get("donnees") or {}
    contractualisation = _ok(session, p, "direction", "suivi_contractualisation", {"marche_id": marche_id})
    controle = _ok(session, p, "direction", "suivi_controle", {"marche_id": marche_id})
    return {
        "marche": {**_resume(m), "contrat": m.get("contrat") or {}},
        "avancement": av[0] if av else None,
        "alertes": alertes.get("alertes", []),
        "contractualisation": (contractualisation or {}).get("donnees"),
        "controle": (controle or {}).get("donnees"),
        "paiements": _paiements(session, {marche_id}),
    }
