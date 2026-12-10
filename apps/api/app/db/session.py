from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def attach_postgres_timezone_listener(target_engine: Engine, timezone_name: str = settings.default_timezone) -> None:
    """Ensure PostgreSQL connections use the application's canonical session timezone."""
    if target_engine.dialect.name != "postgresql":
        return

    @event.listens_for(target_engine, "connect")
    def _set_session_timezone(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SET TIME ZONE %s", (timezone_name,))
        finally:
            cursor.close()


connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
attach_postgres_timezone_listener(engine)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
