"""Configuration commune des tests.

Règle : les tests unitaires tournent sans appel réseau ni LLM réel.
Tout connect() réseau (hors socket Unix) lève une erreur, sauf pour les
tests marqués `integration`.
"""

import socket

import pytest

from pathlib import Path

from core.config import Settings, get_settings

TEST_CORPUS = Path(__file__).parent / "corpus_fictif"

_real_connect = socket.socket.connect
_real_socketpair = socket.socketpair


class NetworkBlockedError(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _block_network(request, monkeypatch):
    if request.node.get_closest_marker("integration"):
        yield
        return

    def guarded(self, address):
        if self.family == getattr(socket, "AF_UNIX", None):
            return _real_connect(self, address)
        raise NetworkBlockedError(f"Appel réseau interdit en test unitaire : {address!r}")

    def local_pair(*args, **kwargs):
        # Windows : socketpair() (boucle d'événements asyncio) passe par un connect() local ; on le laisse passer.
        monkeypatch.setattr(socket.socket, "connect", _real_connect)
        try:
            return _real_socketpair(*args, **kwargs)
        finally:
            monkeypatch.setattr(socket.socket, "connect", guarded)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    monkeypatch.setattr(socket, "socketpair", local_pair)
    yield


@pytest.fixture(autouse=True)
def _isolated_settings(request, monkeypatch, tmp_path):
    """Les tests unitaires n'utilisent jamais le .env local ni un vrai LLM."""
    if request.node.get_closest_marker("integration"):
        yield
        return
    for var in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL", "EMBEDDING_PROVIDER", "RERANKER_PROVIDER"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    from apps.api.voix_engine import VoixSettings, reset_stt_cache  # voix : jamais de vrai modèle en test

    monkeypatch.setitem(VoixSettings.model_config, "env_file", None)
    monkeypatch.setenv("STT_PROVIDER", "fake")
    monkeypatch.setenv("RAG_CORPUS_FICTIF", "true")  # corpus FICTIF : mécanismes testés ; exclu en mode réel
    monkeypatch.setenv("LLM_MODE", "agents")  # tests du chemin outils ; le mode rédaction : tests/test_mode_reel.py
    monkeypatch.setenv("DONNEES_DEMO", "false")  # jeu de démonstration (.env local) : jamais dans les tests
    reset_stt_cache()
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("INBOX_DIR", str(tmp_path / "inbox"))
    for var in ("RATE_LIMIT_CHAT_MIN", "RATE_LIMIT_UPLOAD_MIN", "RATE_LIMIT_LOGIN_MIN"):  # limites : test dédié
        monkeypatch.setenv(var, "100000")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def session():
    """Base SQLite en mémoire, chargée avec les données FICTIVES."""
    from core.db import init_db, make_engine, make_session_factory
    from core.fixtures import load_fixtures

    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    s = make_session_factory(engine)()
    load_fixtures(s)
    yield s
    s.close()
    engine.dispose()


@pytest.fixture
def principal(session):
    from core.context import load_principal

    return lambda user_id, **kw: load_principal(session, user_id, **kw)


@pytest.fixture
def rag_session(session):
    """Base de test avec le corpus FICTIF ingéré (embeddings factices, sans réseau)."""
    from rag.ingest import ingest_corpus

    ingest_corpus(session, TEST_CORPUS)
    return session


@pytest.fixture
def official_session(session):
    """Base de test avec le corpus RÉEL (décrets du JORT, FAQ ONMP) + documents FICTIFS des marchés."""
    from rag.ingest import ingest_corpus

    ingest_corpus(session)
    return session
