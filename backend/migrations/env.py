from alembic import context
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database.base import Base
from app.database.session import engine
import app.models  # Register all model tables in Base.metadata.

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    except SQLAlchemyError as exc:
        original = getattr(exc, "orig", None)
        args = getattr(original, "args", ())
        code = args[0] if args and isinstance(args[0], int) else "unknown"
        raise RuntimeError(f"Migration database error: {type(exc).__name__} (driver code {code})") from None


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
