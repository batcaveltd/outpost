from alembic import context
from sqlalchemy import create_engine

import app.auth.models  # noqa: F401  (registers tables on Base.metadata)
import app.chat.models  # noqa: F401
import app.discord.models  # noqa: F401
import app.network.models  # noqa: F401
import app.network.settings  # noqa: F401
from app.config import get_settings
from app.db import Base

target_metadata = Base.metadata


def run_migrations() -> None:
    engine = create_engine(get_settings().database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations()
