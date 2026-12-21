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
            cursor.execute("SELECT set_config('TimeZone', %s, false)", (timezone_name,))
        finally:
            cursor.close()
        if hasattr(dbapi_connection, "commit") and not getattr(dbapi_connection, "autocommit", False):
            dbapi_connection.commit()


# A local file can briefly be busy while concurrent map and analytics requests
# finish. Let SQLite wait for its writer without replaying a streamed trip.
connect_args = {"check_same_thread": False, "timeout": 25.0} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
attach_postgres_timezone_listener(engine)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
