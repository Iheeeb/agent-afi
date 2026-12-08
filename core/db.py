"""Accès base de données (PostgreSQL en cible, SQLite en mémoire pour les tests unitaires)."""

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite") and ":memory:" in url:
        return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    if url.startswith("sqlite"):  # base fichier de démonstration, partagée entre les threads de l'API
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url)


def vector_available(engine: Engine) -> bool:
    if engine.dialect.name != "postgresql":
        return True  # JSON en test
    with engine.begin() as conn:
        try:
            conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        except Exception:
            pass
    with engine.connect() as conn:
        return bool(conn.exec_driver_sql("SELECT 1 FROM pg_extension WHERE extname='vector'").first())


def init_db(engine: Engine) -> None:
    """Crée les tables de base puis applique les migrations additives versionnées."""
    import core.models  # noqa: F401  enregistre les tables

    has_vec = vector_available(engine)
    tables = [t for t in Base.metadata.sorted_tables
              if t.name != "market_progress_records" and (t.name != "chunk_embeddings" or has_vec)]
    Base.metadata.create_all(engine, tables=tables)
    from core.migrations import run_migrations

    run_migrations(engine)
    if engine.dialect.name == "postgresql":
        _postgres_indexes(engine, has_vec)


def _postgres_indexes(engine: Engine, has_vec: bool) -> None:
    """Index de recherche : plein texte (même expression que la requête, config par passage) et filtres."""
    stmts = [
        # une configuration fixe par index (la conversion texte → regconfig n'est pas IMMUTABLE)
        "CREATE INDEX IF NOT EXISTS ix_chunks_fts_ar ON chunks USING GIN (to_tsvector('arabic', texte_norm)) WHERE ts_config = 'arabic'",
        "CREATE INDEX IF NOT EXISTS ix_chunks_fts_fr ON chunks USING GIN (to_tsvector('french', texte_norm)) WHERE ts_config = 'french'",
        "CREATE INDEX IF NOT EXISTS ix_chunks_filtres ON chunks (statut, confidentialite, date_effet, date_fin)",
        "CREATE INDEX IF NOT EXISTS ix_chunks_doc ON chunks (doc_id, article)",
        "CREATE INDEX IF NOT EXISTS ix_chunks_marche ON chunks (marche_id)",
    ]
    if has_vec:
        stmts.append("CREATE INDEX IF NOT EXISTS ix_chunk_embeddings_hnsw ON chunk_embeddings "
                     "USING hnsw (embedding vector_cosine_ops)")
    with engine.begin() as conn:
        for sql in stmts:
            conn.exec_driver_sql(sql)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
