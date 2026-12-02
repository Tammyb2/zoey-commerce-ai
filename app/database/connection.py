from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.utils.config import settings


# Determine whether the configured database is SQlite.
is_sqlite = settings.database_url.startswith("sqlite")

# SQlite requires a special connection argument when used
# with FastAPI and other threaded application components.

connect_args = {"check_same_thread": False} if is_sqlite else {}

# Create the SQLAlchemy database engine
engine = create_engine(settings.database_url,
                       connect_args=connect_args,
                       pool_pre_ping=True)


# Enable foreign-key enforcement in SQlite.
if is_sqlite:

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection,
                                   connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


# Create the database session factory.
SessionLocal = sessionmaker(bind=engine,
                            class_=Session,
                            autocommit=False,
                            autoflush=False,
                            expire_on_commit=False)

def get_db() -> Generator[Session, None, None]:
    """
    Provide a database session and guarantee its closure.

    This function can later be used as a FastAPI dependency.
    """

    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
