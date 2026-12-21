from logging.config import fileConfig

from alembic import context
from alembic.command import upgrade
from sqlalchemy import engine_from_config, inspect, pool, text

from app.core.config import settings
from app.db.base import Base
from app.models import admin_geo_entities, entities, geo_catalog_entities, trip_entities  # noqa: F401

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        {"sqlalchemy.url": settings.database_url},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        if connection.dialect.name == "postgresql":
            connection.execute(
                text("SELECT set_config('TimeZone', :tz, false)"),
                {"tz": settings.default_timezone},
            )
            connection.commit()
        # Historical revisions require PostGIS. For a brand-new local SQLite DB,
        # create the current schema once and stamp it at head. Never stamp existing data.
        command = getattr(config.cmd_opts, "cmd", None)
        if (
            connection.dialect.name == "sqlite"
            and command
            and command[0] is upgrade
            and config.cmd_opts.revision == "head"
            and not inspect(connection).get_table_names()
        ):
            from alembic.script import ScriptDirectory

            with connection.begin_nested():
                target_metadata.create_all(connection)
                context.configure(connection=connection, target_metadata=target_metadata)
                context.get_context().stamp(ScriptDirectory.from_config(config), "head")
            connection.commit()
            return
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
