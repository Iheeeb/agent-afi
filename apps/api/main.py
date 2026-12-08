"""API de l'agent : santé, conversation, import (N2), validation humaine, journal, interface web sur `/`.

Authentification de démonstration (comptes FICTIFS, mot de passe haché, cookie de session HttpOnly) : l'utilisateur
vient TOUJOURS de la session, jamais d'un user_id envoyé par le client ; ses droits sont relus en base à chaque appel.
"""

import re
import threading
from collections.abc import Iterator
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.orchestrator.chat import ChatEngine, ChatIn, ChatOut, validation_card
from core.config import get_settings
from core.context import Principal, UnknownUserError, load_principal
from core.models import AuditLog, Chunk, Validation
from core.schemas import MENTION_PROJET
from security.auth import RateLimiter, Sessions, verify_password
from security.guard import CallContext, ValidationDecisionError, approve_validation, visible_validations
from tools.registry import build_registry

STATIC = Path(__file__).parent / "static"
FORMATS = {".pdf", ".docx", ".xlsx"}

app = FastAPI(title="Agent IA AFI (core)", version="0.2.0")
from core.llm import ETAT_LLM, prechauffer_llm_en_fond  # noqa: E402

app.router.on_startup.append(prechauffer_llm_en_fond)  # modèle local chargé au démarrage (keep_alive long)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/v2", StaticFiles(directory=Path(__file__).parents[1] / "web" / "dist", html=True, check_dir=False), name="v2")  # nouvelle interface (build Vite)
COOKIE = "afi_session"
SESSIONS = Sessions()
LIMITES = RateLimiter()
EN_TETES = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
                               "form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), payment=(), usb=(), microphone=(self)",  # micro : dictée locale seulement
    "Cache-Control": "no-store",
}


@app.middleware("http")
async def en_tetes_securite(request: Request, call_next):
    """En-têtes de sécurité ; refus avant lecture du corps : origine étrangère (CSRF) ou corps trop gros."""
    refus = None
    origine = request.headers.get("origin")
    if request.method == "POST" and origine and origine.split("://", 1)[-1] != request.headers.get("host"):
        refus = JSONResponse({"detail": "Origine refusée."}, status_code=403)
    else:
        try:
            taille = int(request.headers.get("content-length") or 0)
        except ValueError:
            taille = 0
        maxi = (get_settings().max_import_mo + 1) * 1024 * 1024 if request.url.path.startswith("/api/upload") else 512 * 1024
        if taille > maxi:
            refus = JSONResponse({"detail": "Requête trop volumineuse."}, status_code=413)
    response = refus or await call_next(request)
    response.headers.update(EN_TETES)
    return response

_registry = build_registry()
_factory = None
_lock = threading.Lock()


def get_session() -> Iterator[Session]:
    """Base de l'API ; au premier appel : tables, données FICTIVES et corpus si absents."""
    global _factory
    with _lock:
        if _factory is None:
            from core.db import init_db, make_engine, make_session_factory
            from core.fixtures import load_fixtures
            from rag.ingest import ingest_corpus

            engine = make_engine(get_settings().database_url)
            init_db(engine)
            factory = make_session_factory(engine)
            with factory() as s:
                load_fixtures(s)
                if get_settings().donnees_demo:  # jeu de démonstration enrichi (.env), jamais dans les tests
                    from core.fixtures import load_demo

                    load_demo(s)
                    from core.fixtures import seed_validations

                    seed_validations(s, _registry)
                if not s.scalar(select(func.count()).select_from(Chunk)):
                    ingest_corpus(s)
            _factory = factory
    with _factory() as s:
        yield s


def get_engine() -> ChatEngine:
    s = get_settings()
    if s.llm_provider == "fake":
        return ChatEngine(_registry, None, "fake (routage par mots-clés)")
    from core.llm import get_chat_model

    return ChatEngine(_registry, get_chat_model(s), f"{s.llm_provider}:{s.llm_model}")


def _principal(session: Session, user_id: str) -> Principal:
    try:
        return load_principal(session, user_id)
    except UnknownUserError as exc:
        raise HTTPException(403, str(exc)) from exc


def current_user(request: Request, session: Session = Depends(get_session)) -> Principal:
    """Utilisateur connecté (cookie de session) : seule source d'identité de l'API."""
    user_id = SESSIONS.get(request.cookies.get(COOKIE))
    if user_id is None:
        raise HTTPException(401, "Connexion requise.")
    return _principal(session, user_id)


def _limite(cle: str, limite: int) -> None:
    if not LIMITES.allow(cle, limite):
        raise HTTPException(429, "Trop de requêtes : réessayez dans une minute.")


# ---------------------------------------------------------------------- pages et informations
V2_INDEX = Path(__file__).parents[1] / "web" / "dist" / "index.html"


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Nouvelle interface (build Vite d'apps/web) ; l'ancienne si le build manque."""
    return FileResponse(V2_INDEX if V2_INDEX.exists() else STATIC / "index.html")


@app.get("/v1", include_in_schema=False)
def index_v1() -> FileResponse:
    """Ancienne interface, gardée en secours."""
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {
        "statut": "ok",
        "pret": {"llm", "rag", "voix"} <= ETAT_LLM["prechauffage"],  # modèles chargés : la démo peut commencer
        "env": s.app_env,
        "llm_provider": s.llm_provider,
        "avertissement": "Prototype hackathon : textes publics et données fictives uniquement.",
    }


@app.get("/api/info")
def info() -> dict:
    s = get_settings()
    return {"llm_provider": s.llm_provider, "llm_model": s.llm_model or "routage par mots-clés", "etat_llm": ETAT_LLM["etat"],
            "donnees": "FICTIVES", "mention": MENTION_PROJET}


@app.get("/api/users")
def users(session: Session = Depends(get_session)) -> list[dict]:
    """Comptes FICTIFS actifs proposés à l'écran de connexion (jamais les empreintes)."""
    from core.models import Identifiant, User

    q = select(User).join(Identifiant, Identifiant.user_id == User.id).where(User.actif.is_(True)).order_by(User.id)
    return [{"id": u.id, "libelle": u.libelle, "roles": u.roles} for u in session.scalars(q)]


# ---------------------------------------------------------------------- connexion
class LoginIn(BaseModel):
    user_id: str
    mot_de_passe: str


@app.post("/api/login")
def login(inp: LoginIn, request: Request, response: Response, session: Session = Depends(get_session)) -> dict:
    s = get_settings()
    _limite(f"login:{request.client.host if request.client else '?'}", s.rate_limit_login_min)
    _limite(f"login-compte:{inp.user_id}", s.rate_limit_login_min)  # aussi par compte : derrière un proxy, l'adresse est partagée
    from core.models import Identifiant, User

    ident, u = session.get(Identifiant, inp.user_id), session.get(User, inp.user_id)
    ok = verify_password(inp.mot_de_passe, ident.empreinte if ident and u and u.actif else None)  # temps constant
    if not ok:
        raise HTTPException(401, "Identifiant ou mot de passe incorrect.")
    p = _principal(session, inp.user_id)
    response.set_cookie(COOKIE, SESSIONS.create(p.user_id), httponly=True, samesite="strict",
                        secure=s.session_cookie_secure, max_age=8 * 3600, path="/")
    return {"id": p.user_id, "roles": list(p.roles)}


@app.post("/api/logout")
def logout(request: Request, response: Response) -> dict:
    SESSIONS.delete(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")
    return {"statut": "deconnecte"}


@app.get("/api/me")
def me(p: Principal = Depends(current_user)) -> dict:
    return {"id": p.user_id, "roles": list(p.roles)}


# ---------------------------------------------------------------------- conversation
@app.post("/api/chat", response_model=ChatOut)
def chat(inp: ChatIn, session: Session = Depends(get_session), engine: ChatEngine = Depends(get_engine),
         p: Principal = Depends(current_user)) -> ChatOut:
    _limite(f"chat:{p.user_id}", get_settings().rate_limit_chat_min)
    from agents.orchestrator import memoire

    try:
        inp = memoire.preparer(session, p, inp)  # historique du serveur (fait foi) + mémoire structurée
    except memoire.ConversationInterdite as exc:
        raise HTTPException(404, str(exc)) from exc
    out = engine.answer(session, p, inp)  # inp.user_id éventuel : ignoré
    memoire.enregistrer(session, p, inp.conversation_id, inp.message, out)
    return out


# ---------------------------------------------------------------------- import (N2)
@app.post("/api/upload")
async def upload(fichier: UploadFile = File(...), marche_id: str | None = Form(None),
                 session: Session = Depends(get_session), p: Principal = Depends(current_user)) -> dict:
    s = get_settings()
    _limite(f"upload:{p.user_id}", s.rate_limit_upload_min)
    if not set(p.roles) & set(_registry.tools["import_file"].roles):  # refus AVANT toute écriture sur le disque
        raise HTTPException(403, "Votre rôle ne permet pas d'importer un fichier.")
    name = re.sub(r"[^\w.\- ]", "_", Path(fichier.filename or "").name).strip()
    if not name or Path(name).suffix.lower() not in FORMATS:
        raise HTTPException(400, "Formats acceptés : PDF, DOCX, XLSX.")
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)", Path(name).stem, re.I):  # noms de périphériques Windows
        raise HTTPException(400, "Nom de fichier réservé.")
    if any(v.outil == "import_file" and (v.parametres or {}).get("fichier") == name for v in
           session.scalars(select(Validation).where(Validation.statut == "en_attente"))):
        raise HTTPException(409, "Un import de ce fichier attend déjà une validation : renommez le fichier.")
    data = await fichier.read(s.max_import_mo * 1024 * 1024 + 1)
    if len(data) > s.max_import_mo * 1024 * 1024:
        raise HTTPException(413, f"Fichier trop volumineux (> {s.max_import_mo} Mo).")
    s.inbox_dir.mkdir(parents=True, exist_ok=True)
    (s.inbox_dir / name).write_bytes(data)
    params = {"fichier": name, "marche_id": marche_id or None}
    r = _registry.call(CallContext(session, p, "passation"), "import_file", params)
    out = {"statut": r.statut, "message": r.message, "fichier": name}
    if r.statut == "validation_requise":
        out["validation"] = validation_card(_registry, "import_file", r, p)
    return out


# ---------------------------------------------------------------------- validation humaine N2
class DecisionIn(BaseModel):
    approuve: bool
    motif: str | None = None


@app.post("/api/validations/{validation_id}")
def decide(validation_id: str, inp: DecisionIn, session: Session = Depends(get_session),
           approver: Principal = Depends(current_user)) -> dict:
    v0 = session.get(Validation, validation_id)
    requester = _principal(session, v0.demande_par) if v0 else None  # avant l'approbation : pas d'approbation orpheline
    try:
        v = approve_validation(session, approver, validation_id, inp.approuve, inp.motif)
    except ValidationDecisionError as exc:
        raise HTTPException(403, str(exc)) from exc
    out: dict = {"validation_id": v.id, "statut": v.statut, "outil": v.outil}
    if not inp.approuve:
        return out
    r = _registry.call(CallContext(session, requester, v.agent), v.outil, v.parametres, validation_id=v.id)
    out.update(statut=r.statut if r.statut != "ok" else "executee", resultat=r.donnees, message=r.message)
    if v.outil == "import_file" and r.statut == "ok":  # import validé : contrôle du dossier (N1)
        c = _registry.call(CallContext(session, requester, "passation"), "check_dossier",
                           {"fichier_id": r.donnees["fichier_id"]})
        out["controle"] = {"statut": c.statut, "message": c.message, "donnees": c.donnees}
    return out


@app.get("/api/validations")
def pending(session: Session = Depends(get_session), p: Principal = Depends(current_user)) -> list[dict]:
    rows = {v.id: v for v in visible_validations(session, p)}
    for v in session.scalars(select(Validation).where(Validation.decide_par == p.user_id)):  # historique du valideur
        rows.setdefault(v.id, v)
    lies = lambda v: p.user_id in (v.demande_par, v.decide_par)  # noqa: E731 : demandeur ou valideur
    return [{
        "validation_id": v.id,
        "outil": v.outil,
        "apercu": v.apercu,
        "demande_par": v.demande_par,
        "peut_valider": v.statut == "en_attente" and v.demande_par != p.user_id
        and bool(set(p.roles) & set(v.roles_validateurs)),
        "statut": v.statut,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "decide_par": v.decide_par if lies(v) else None,
        "decided_at": v.decided_at.isoformat() if lies(v) and v.decided_at else None,
        "motif": v.motif if lies(v) else None,
    } for v in sorted(rows.values(), key=lambda v: v.created_at, reverse=True)]


# ---------------------------------------------------------------------- journal
@app.get("/api/journal")
def journal(limit: int = Query(50, ge=1, le=200), session: Session = Depends(get_session), p: Principal = Depends(current_user)) -> list[dict]:
    if not set(p.roles) & {"direction_generale", "admin_juridique", "service_marches"}:
        raise HTTPException(403, "Consultation du journal réservée (DG, service des marchés, admin juridique).")
    rows = session.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 200))).all()
    return [{"id": a.id, "type": a.type, "user_id": a.user_id, "agent": a.agent, "outil": a.outil,
             "statut": a.statut, "date": str(a.horodatage)} for a in rows]


# ---------------------------------------------------------------------- fichiers (dépôt en discussion, téléchargement)
from apps.api.fichiers import router as fichiers_router  # noqa: E402  (après current_user / get_session)
from apps.api.routes_voix import router as voix_router  # noqa: E402
from apps.api.tableaux import router as tableaux_router  # noqa: E402

app.include_router(fichiers_router)
app.include_router(voix_router)
app.include_router(tableaux_router)
