"""Engine setup, schema creation/migration, and the few spots where SQLite and PostgreSQL differ."""

from sqlalchemy import Connection, Engine, create_engine, event, inspect, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from . import models as m
from .config import Settings


def make_engine(settings: Settings) -> Engine:
    if settings.database_url is None:
        settings.db_file.parent.mkdir(parents=True, exist_ok=True)  # a fresh clone has no var/
    if settings.url.startswith("sqlite"):
        engine = create_engine(settings.url, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _on_connect(dbapi_conn, _):
            # Python's sqlite3 commits before every DDL statement by default, which made a failed migration
            # leave a half-renamed table behind. Hand transactions to SQLAlchemy so DDL rolls back too.
            dbapi_conn.isolation_level = None
            dbapi_conn.execute("PRAGMA foreign_keys=ON")  # off by default in SQLite; must be set outside a transaction

        @event.listens_for(engine, "begin")
        def _on_begin(conn):
            conn.exec_driver_sql("BEGIN")

        return engine
    return create_engine(settings.url, pool_pre_ping=True)


def make_sessionmaker(engine: Engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False)


# ---- dialect differences ------------------------------------------------------------------------------------------


def defer_constraints(conn: Connection) -> None:
    """Check foreign keys at commit, so a reseed can delete and reinsert parents inside one transaction."""
    if conn.dialect.name == "sqlite":
        conn.execute(text("PRAGMA defer_foreign_keys=ON"))
    else:
        conn.execute(text("SET CONSTRAINTS ALL DEFERRED"))  # works because catalogue FKs are DEFERRABLE


def is_unique_violation(e: IntegrityError, index: str, sqlite_columns: str) -> bool:
    """True if `e` broke the unique index `index`. SQLite names columns, not the index, in its message."""
    pg = getattr(e.orig, "diag", None)
    if pg is not None:
        return getattr(e.orig, "sqlstate", None) == "23505" and pg.constraint_name == index
    return f"UNIQUE constraint failed: {sqlite_columns}" in str(e.orig)


def is_fk_violation(e: IntegrityError) -> bool:
    if getattr(e.orig, "diag", None) is not None:
        return getattr(e.orig, "sqlstate", None) == "23503"
    return "FOREIGN KEY constraint failed" in str(e.orig)


# ---- schema --------------------------------------------------------------------------------------------------------


def get_meta(conn: Connection, key: str) -> str | None:
    return conn.execute(select(m.Meta.value).where(m.Meta.key == key)).scalar_one_or_none()


def set_meta(conn: Connection, key: str, value: str) -> None:
    if conn.execute(update(m.Meta).where(m.Meta.key == key).values(value=value)).rowcount == 0:
        conn.execute(m.Meta.__table__.insert().values(key=key, value=value))


def prepare(engine: Engine) -> None:
    """Create the schema, or migrate an older one in place. Idempotent; runs at API start and before every seed."""
    tables = set(inspect(engine).get_table_names())
    with engine.begin() as conn:
        if "supplier_flag" in tables and "meta" not in tables:
            _migrate_v1_to_v2(conn)
        m.Base.metadata.create_all(conn)
        if get_meta(conn, "schema_version") is None:
            set_meta(conn, "schema_version", m.SCHEMA_VERSION)


def _migrate_v1_to_v2(conn: Connection) -> None:
    """v1 had status active|cleared and no review columns. Keep every flag: active becomes reported, and the
    supplier's current factories become the flag's snapshot. v1 only ever existed on SQLite."""
    # Indexes move with a renamed table and keep their names, which the new table needs: drop them first.
    for (name,) in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'supplier_flag' "
                                     "AND sql IS NOT NULL")).all():
        conn.execute(text(f'DROP INDEX "{name}"'))
    conn.execute(text("ALTER TABLE supplier_flag RENAME TO supplier_flag_v1"))
    m.Base.metadata.create_all(conn)
    conn.execute(text("""
        INSERT INTO supplier_flag (id, supplier_id, status, reason, flagged_by_finisher_id, flagged_at, cleared_at, clear_note)
        SELECT id, supplier_id, CASE status WHEN 'active' THEN 'reported' ELSE 'cleared' END,
               reason, flagged_by_finisher_id, flagged_at, cleared_at, clear_note
        FROM supplier_flag_v1"""))
    conn.execute(text("""
        INSERT INTO flag_factory (flag_id, factory_id)
        SELECT f.id, fa.factory_id FROM supplier_flag f JOIN factory fa ON fa.supplier_id = f.supplier_id
        WHERE f.status = 'reported'"""))
    conn.execute(text("DROP TABLE supplier_flag_v1"))
