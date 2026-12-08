"""Migrations versionnées et additives pour les bases déjà initialisées."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, MetaData, String, Table, func, insert, inspect, select
from sqlalchemy.engine import Connection, Engine

from core.models import MarketProgressRecord

_VERSION = "2026_12_06_01_market_progress_records"
_CORRECTION_INDEX_VERSION = "2026_12_07_01_unique_progress_correction"
_metadata = MetaData()
_versions = Table(
    "schema_migrations",
    _metadata,
    Column("version", String(100), primary_key=True),
    Column("applied_at", DateTime(timezone=True), nullable=False),
)


def _validate_progress_table(conn: Connection) -> None:
    inspector = inspect(conn)
    if "market_progress_records" not in inspector.get_table_names():
        raise RuntimeError("Migration incomplète : market_progress_records est absente.")

    required = {column.name for column in MarketProgressRecord.__table__.columns}
    existing = {column["name"] for column in inspector.get_columns("market_progress_records")}
    missing = required - existing
    if missing:
        raise RuntimeError(
            "La table market_progress_records existe avec un schéma incomplet ; "
            f"colonnes manquantes : {', '.join(sorted(missing))}."
        )
    checks = {
        constraint["name"]
        for constraint in inspector.get_check_constraints("market_progress_records")
    }
    if not {"ck_market_progress_pct", "ck_market_progress_correction_pair"} <= checks:
        raise RuntimeError("La table market_progress_records existe sans ses contraintes de validation requises.")


def run_migrations(engine: Engine) -> None:
    """Applique les migrations additives des relevés sans altérer les données préexistantes."""
    with engine.begin() as conn:
        if "schema_migrations" not in inspect(conn).get_table_names():
            _versions.create(conn)
        else:
            columns = {column["name"] for column in inspect(conn).get_columns("schema_migrations")}
            if not {"version", "applied_at"} <= columns:
                raise RuntimeError("La table schema_migrations existe avec un schéma incompatible.")

        applied = conn.execute(select(_versions.c.version).where(_versions.c.version == _VERSION)).first()
        if applied is None:
            MarketProgressRecord.__table__.create(conn, checkfirst=True)
            _validate_progress_table(conn)
            conn.execute(
                insert(_versions).values(version=_VERSION, applied_at=datetime.now(timezone.utc))
            )
        else:
            _validate_progress_table(conn)

        correction_index = next(
            index for index in MarketProgressRecord.__table__.indexes
            if index.name == "uq_market_progress_corrects_id"
        )
        index_applied = conn.execute(
            select(_versions.c.version).where(_versions.c.version == _CORRECTION_INDEX_VERSION)
        ).first()
        if index_applied is None:
            duplicate_target = conn.execute(
                select(MarketProgressRecord.corrects_id)
                .where(MarketProgressRecord.corrects_id.is_not(None))
                .group_by(MarketProgressRecord.corrects_id)
                .having(func.count() > 1)
                .limit(1)
            ).first()
            if duplicate_target is not None:
                raise RuntimeError(
                    "Migration d'unicité interrompue sans modification des données : "
                    f"le relevé #{duplicate_target[0]} possède plusieurs corrections. "
                    "Une résolution explicite de cette branche est nécessaire."
                )
            correction_index.create(conn, checkfirst=True)
            conn.execute(
                insert(_versions).values(
                    version=_CORRECTION_INDEX_VERSION,
                    applied_at=datetime.now(timezone.utc),
                )
            )
        else:
            indexes = inspect(conn).get_indexes("market_progress_records")
            unique_index = next(
                (index for index in indexes if index["name"] == correction_index.name),
                None,
            )
            if unique_index is None or not unique_index.get("unique"):
                raise RuntimeError("La migration d'unicité des corrections est marquée appliquée, mais son index est absent.")
