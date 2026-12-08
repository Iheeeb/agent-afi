"""Chargement des données FICTIVES (utilisateurs, marchés) depuis data/fixtures."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml
from sqlalchemy.orm import Session

from core.config import ROOT_DIR
from core.models import Identifiant, Market, User

FIXTURES_DIR = ROOT_DIR / "data" / "fixtures"


def _load(path: Path) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def load_fixtures(session: Session, fixtures_dir: Path = FIXTURES_DIR) -> None:
    for u in _load(fixtures_dir / "users.yaml"):
        session.merge(User(**{k: v for k, v in u.items() if k != "mot_de_passe"}))  # empreinte : security/auth
        if u.get("mot_de_passe"):  # table privée des identifiants (empreinte scrypt seulement)
            session.flush()
            session.merge(Identifiant(user_id=u["id"], empreinte=u["mot_de_passe"], cree_par="fixtures"))
    for m in _load(fixtures_dir / "markets.yaml"):
        m = dict(m)
        if m.get("montant_estime_ttc") is not None:
            m["montant_estime_ttc"] = Decimal(m["montant_estime_ttc"])
        if m.get("date_limite_offres"):
            m["date_limite_offres"] = date.fromisoformat(str(m["date_limite_offres"]))
        session.merge(Market(fictif=True, **m))
    session.commit()


def load_demo(session: Session, path: Path = FIXTURES_DIR / "demo" / "demo.yaml") -> None:
    """Jeu de démonstration enrichi (DONNEES_DEMO=true) : idempotent, ne réécrit pas ce qui existe déjà."""
    from sqlalchemy import func, select

    from core.models import HumanRequest, MarketProgressRecord, PaymentEvent

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for c in data.get("comptes", []):  # regroupement des rôles en cinq espaces
        u = session.get(User, c["id"])
        if u:
            u.libelle = c.get("libelle", u.libelle)
            if c.get("roles"):
                u.roles = list(c["roles"])
    for uid in data.get("masquer", []):  # comptes de test retirés de l'écran de connexion
        u = session.get(User, uid)
        if u:
            u.actif = False
    for m in data.get("marches", []):
        m = dict(m)
        if m.get("montant_estime_ttc") is not None:
            m["montant_estime_ttc"] = Decimal(m["montant_estime_ttc"])
        m["date_limite_offres"] = date.fromisoformat(str(m["date_limite_offres"])) if m.get("date_limite_offres") else None
        session.merge(Market(fictif=False, **m))  # données de démonstration : comparaisons D07 permises
    session.flush()
    for mid, points in (data.get("releves") or {}).items():
        if session.scalar(select(func.count()).select_from(MarketProgressRecord).where(MarketProgressRecord.market_id == mid)):
            continue
        for d, pct in points:
            session.add(MarketProgressRecord(market_id=mid, date_releve=date.fromisoformat(d), avancement_pct=Decimal(str(pct)),
                                             source_information="Rapport mensuel de chantier",
                                             author_information="Maître d'œuvre", saisi_par="demo"))
    for dc in data.get("decomptes", []):
        exists = select(func.count()).select_from(PaymentEvent).where(
            PaymentEvent.market_id == dc["marche"], PaymentEvent.decompte == dc["decompte"])
        if session.scalar(exists):
            continue
        for etape, d, montant in dc["etapes"]:
            session.add(PaymentEvent(market_id=dc["marche"], decompte=dc["decompte"], etape=etape, date_etape=date.fromisoformat(d),
                                     montant=Decimal(montant), piece=f"{dc['decompte']} : pièce justificative", saisi_par="demo"))
    for h in data.get("demandes", []):
        if session.scalar(select(func.count()).select_from(HumanRequest).where(HumanRequest.objet == h["objet"])):
            continue
        session.add(HumanRequest(market_id=h["marche"], destinataire_role=h["role"], objet=h["objet"], cree_par="agent_marches"))
    session.commit()


def seed_validations(session: Session, registry, path: Path = FIXTURES_DIR / "demo" / "demo.yaml") -> None:
    """Demandes N2 de démonstration, créées par l'outil réel (droits, aperçu, empreinte) au nom du demandeur.

    Idempotent : une demande déjà créée (en attente, approuvée ou refusée) n'est jamais recréée.
    """
    from sqlalchemy import select

    from core.models import Validation
    from security.guard import CallContext
    from core.context import load_principal

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for v in data.get("validations", []):
        deja = session.scalars(select(Validation).where(Validation.outil == v["outil"], Validation.demande_par == v["demandeur"])).all()
        if any(x.parametres.get("marche_id") == v["parametres"]["marche_id"] for x in deja):
            continue
        registry.call(CallContext(session, load_principal(session, v["demandeur"]), v["agent"]), v["outil"], dict(v["parametres"]))
    session.commit()
