"""Registre d'outils et garde-fou : POINT UNIQUE de tout appel d'outil.

Ordre des contrôles dans `ToolRegistry.call` :
  1. l'outil existe (sinon refus ; un nom d'action réservée N3 reçoit un refus expliqué) ;
  2. l'agent appelant est autorisé ;
  3. l'utilisateur a un rôle autorisé ;
  4. les paramètres respectent le schéma d'entrée ;
  5. niveau : N1 => exécution ; N2 => aperçu + demande de validation, RIEN n'est exécuté tant qu'un
     utilisateur habilité n'a pas approuvé CES paramètres exacts (empreinte SHA-256) ;
  6. journalisation de chaque appel, refus compris.

L'approbation (`approve_validation`) n'est PAS un outil : le LLM ne peut pas l'appeler.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from core.context import Principal
from core.models import Validation, utcnow
from security.audit import audit, canonical, sha256
from security.reserved import RESERVED_ACTIONS, is_reserved_tool_name, refusal

AGENTS = ("orchestrateur", "passation", "execution", "direction")


class Niveau(StrEnum):
    N1 = "N1"  # autonome
    N2 = "N2"  # sur confirmation humaine


class ToolRefused(Exception):
    """Refus métier levé par un handler (ex. marché non autorisé, pièce manquante)."""


@dataclass(frozen=True)
class CallContext:
    session: Session
    principal: Principal
    agent: str


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    niveau: Niveau
    agents: tuple[str, ...]
    roles: tuple[str, ...]
    handler: Callable[[CallContext, Any], Any]
    # N2 uniquement : aperçu présenté à l'humain, et rôles pouvant valider.
    preview: Callable[[CallContext, Any], dict] | None = None
    validator_roles: tuple[str, ...] = ()
    # N2 : contrôle supplémentaire au moment de l'exécution (ex. version du marché inchangée).
    precheck: Callable[[CallContext, Any, Validation], None] | None = None


class ToolResult(BaseModel):
    statut: Literal["ok", "refuse", "validation_requise", "erreur"]
    outil: str
    donnees: Any = None
    message: str = ""
    validation_id: str | None = None
    apercu: dict[str, Any] | None = None
    audit_id: int | None = None


def params_fingerprint(tool: str, params: dict[str, Any]) -> str:
    return sha256(canonical({"outil": tool, "parametres": params}))


@dataclass
class ToolRegistry:
    tools: dict[str, ToolSpec] = field(default_factory=dict)

    def register(self, spec: ToolSpec) -> ToolSpec:
        if is_reserved_tool_name(spec.name):
            raise ValueError(f"Outil interdit : '{spec.name}' correspond à une action réservée à l'humain (N3).")
        if spec.name in self.tools:
            raise ValueError(f"Outil déjà enregistré : {spec.name}")
        unknown = set(spec.agents) - set(AGENTS)
        if unknown:
            raise ValueError(f"Agents inconnus pour {spec.name} : {unknown}")
        if spec.niveau == Niveau.N2 and (spec.preview is None or not spec.validator_roles):
            raise ValueError(f"L'outil N2 {spec.name} doit déclarer un aperçu et des rôles validateurs.")
        self.tools[spec.name] = spec
        return spec

    def catalog(self, agent: str | None = None) -> list[dict[str, Any]]:
        return [
            {
                "nom": s.name,
                "description": s.description,
                "niveau": s.niveau.value,
                "agents": list(s.agents),
                "roles": list(s.roles),
                "entree": s.input_model.model_json_schema(),
                "sortie": s.output_model.model_json_schema(),
            }
            for s in self.tools.values()
            if agent is None or agent in s.agents
        ]

    # ------------------------------------------------------------------ appel unique
    def call(
        self, ctx: CallContext, name: str, params: dict[str, Any], validation_id: str | None = None
    ) -> ToolResult:
        try:
            result = self._call(ctx, name, params, validation_id)
        except Exception as exc:  # erreur imprévue : on annule et on journalise
            ctx.session.rollback()
            result = ToolResult(statut="erreur", outil=name, message=f"Erreur interne : {type(exc).__name__}")
        entry = audit(
            ctx.session,
            "appel_outil",
            user_id=ctx.principal.user_id,
            agent=ctx.agent,
            outil=name,
            statut=result.statut,
            contenu={
                "parametres": params,
                "validation_id": result.validation_id or validation_id,
                "message": result.message,
                "resultat": result.donnees if result.statut == "ok" else None,
            },
        )
        ctx.session.commit()
        result.audit_id = entry.id
        return result

    def _call(self, ctx: CallContext, name: str, params: dict[str, Any], validation_id: str | None) -> ToolResult:
        spec = self.tools.get(name)
        if spec is None:
            reserved = next((a for a in RESERVED_ACTIONS if a in name.lower()), None)
            if reserved or is_reserved_tool_name(name):
                r = refusal(reserved or name)
                return ToolResult(statut="refuse", outil=name, message=r["message"], donnees=r)
            return ToolResult(statut="refuse", outil=name, message=f"Outil inconnu : {name}")
        if ctx.agent not in spec.agents:
            return ToolResult(statut="refuse", outil=name, message=f"L'agent '{ctx.agent}' n'est pas autorisé à utiliser {name}.")
        if not set(ctx.principal.roles) & set(spec.roles):
            return ToolResult(statut="refuse", outil=name, message=f"Vos rôles ne permettent pas d'utiliser {name}.")
        try:
            inp = spec.input_model.model_validate(params)
        except ValidationError as exc:
            return ToolResult(statut="erreur", outil=name, message=f"Paramètres invalides : {exc.errors(include_url=False)}")
        canon = inp.model_dump(mode="json")

        try:
            if spec.niveau == Niveau.N1:
                return self._execute(ctx, spec, inp)
            if validation_id is None:
                return self._request_validation(ctx, spec, inp, canon)
            return self._execute_validated(ctx, spec, inp, canon, validation_id)
        except ToolRefused as exc:
            ctx.session.rollback()
            return ToolResult(statut="refuse", outil=name, message=str(exc))

    def _execute(self, ctx: CallContext, spec: ToolSpec, inp: BaseModel) -> ToolResult:
        out = spec.output_model.model_validate(spec.handler(ctx, inp))
        return ToolResult(statut="ok", outil=spec.name, donnees=out.model_dump(mode="json"))

    def _request_validation(self, ctx: CallContext, spec: ToolSpec, inp: BaseModel, canon: dict) -> ToolResult:
        apercu = spec.preview(ctx, inp)  # type: ignore[misc]  (peut lever ToolRefused)
        v = Validation(
            id=str(uuid.uuid4()),
            outil=spec.name,
            agent=ctx.agent,
            parametres=canon,
            empreinte_parametres=params_fingerprint(spec.name, canon),
            apercu=apercu,
            roles_validateurs=list(spec.validator_roles),
            demande_par=ctx.principal.user_id,
        )
        ctx.session.add(v)
        ctx.session.flush()
        return ToolResult(
            statut="validation_requise",
            outil=spec.name,
            validation_id=v.id,
            apercu=apercu,
            message=(
                "Action N2 : rien n'a été modifié. Une personne habilitée "
                f"({', '.join(spec.validator_roles)}) doit approuver exactement ces paramètres."
            ),
        )

    def _execute_validated(
        self, ctx: CallContext, spec: ToolSpec, inp: BaseModel, canon: dict, validation_id: str
    ) -> ToolResult:
        v = ctx.session.get(Validation, validation_id)
        if v is None or v.outil != spec.name:
            raise ToolRefused("Validation inconnue pour cet outil.")
        if v.statut != "approuvee":
            raise ToolRefused(f"Validation non approuvée (statut : {v.statut}).")
        if v.empreinte_parametres != params_fingerprint(spec.name, canon):
            raise ToolRefused("Les paramètres diffèrent de ceux qui ont été validés : nouvelle validation requise.")
        if spec.precheck:
            spec.precheck(ctx, inp, v)
        result = self._execute(ctx, spec, inp)
        v.statut = "executee"
        result.validation_id = v.id
        return result


# ---------------------------------------------------------------------- décision humaine
class ValidationDecisionError(PermissionError):
    pass


def visible_validations(session: Session, principal: Principal) -> list[Validation]:
    """Validations visibles selon les mêmes règles que la file API."""
    own = session.scalars(
        select(Validation).where(Validation.demande_par == principal.user_id).order_by(Validation.created_at.desc())
    ).all()
    waiting = session.scalars(
        select(Validation).where(Validation.statut == "en_attente").order_by(Validation.created_at.desc())
    ).all()
    rows = {validation.id: validation for validation in own}
    for validation in waiting:
        if set(principal.roles) & set(validation.roles_validateurs):
            rows[validation.id] = validation
    return sorted(rows.values(), key=lambda validation: validation.created_at, reverse=True)


def approve_validation(
    session: Session, approver: Principal, validation_id: str, approuve: bool, motif: str | None = None
) -> Validation:
    """Décision d'un HUMAIN habilité sur une demande N2. Appelée par l'API/CLI, jamais par le LLM."""
    v = session.get(Validation, validation_id)
    if v is None:
        raise ValidationDecisionError("Validation inconnue.")
    if v.statut != "en_attente":
        raise ValidationDecisionError(f"Validation déjà traitée (statut : {v.statut}).")
    if not set(approver.roles) & set(v.roles_validateurs):
        audit(session, "validation", user_id=approver.user_id, outil=v.outil, statut="refuse",
              contenu={"validation_id": v.id, "motif": "rôle non habilité"})
        session.commit()
        raise ValidationDecisionError("Vous n'êtes pas habilité à valider cette action.")
    if approver.user_id == v.demande_par:  # séparation des tâches (décision du 29/11) : jamais juge de sa propre demande
        audit(session, "validation", user_id=approver.user_id, outil=v.outil, statut="refuse",
              contenu={"validation_id": v.id, "motif": "demandeur et validateur identiques"})
        session.commit()
        raise ValidationDecisionError("Une autre personne que le demandeur doit valider cette action.")
    statut ="approuvee" if approuve else "rejetee"
    n = session.execute(update(Validation).where(Validation.id == v.id, Validation.statut == "en_attente")
                        .values(statut=statut, decide_par=approver.user_id, decided_at=utcnow(), motif=motif)).rowcount
    if n != 1:  # une autre décision est passée entre la lecture et l'écriture
        session.rollback()
        raise ValidationDecisionError("Validation déjà traitée.")
    session.refresh(v)
    audit(session, "validation", user_id=approver.user_id, outil=v.outil, statut=v.statut,
          contenu={"validation_id": v.id, "empreinte": v.empreinte_parametres, "motif": motif})
    session.commit()
    return v
