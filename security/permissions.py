"""Droits d'accès, vérifiés par le code (jamais par le LLM)."""

from sqlalchemy import ColumnElement, false, or_, true

from core.context import Principal
from core.models import Market
from core.schemas import CONF_RANK, Confidentialite

ROLES = (
    "service_marches",
    "acheteur_public",
    "direction_technique",
    "direction_financiere",
    "direction_generale",
    "membre_commission",
    "secretariat_permanent",
    "admin_juridique",
)


def _conf_allowed(p: Principal) -> list[str]:
    max_rank = CONF_RANK[Confidentialite(p.niveau_confidentialite)]
    return [c.value for c, r in CONF_RANK.items() if r <= max_rank]


def _demo() -> bool:
    """Jeu de démonstration (DONNEES_DEMO=true) : les marchés de test M-FICTIF-* sont masqués de l'interface."""
    from core.config import get_settings

    return get_settings().donnees_demo


def can_read_market(p: Principal, m: Market) -> bool:
    if not p.roles:
        return False
    if _demo() and m.id.startswith("M-FICTIF-"):
        return False
    if m.confidentialite not in _conf_allowed(p):
        return False
    return "*" in p.directions or m.direction in p.directions


def market_read_filter(p: Principal) -> ColumnElement[bool]:
    """Filtre SQL appliqué AVANT toute recherche de marchés."""
    if not p.roles:
        return false()
    direction_ok = true() if "*" in p.directions else Market.direction.in_(p.directions or ["__aucune__"])
    filtre = Market.confidentialite.in_(_conf_allowed(p)) & or_(direction_ok)
    return filtre & Market.id.notlike("M-FICTIF-%") if _demo() else filtre
