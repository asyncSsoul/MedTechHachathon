"""
Database connection, initialization, and dependency injection.
"""

import logging
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool, QueuePool

from config import Settings, get_settings
from models import Base

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages database connections and lifecycle."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine = None
        self.SessionLocal = None

    def init_db(self):
        """Initialize database connection pool and create tables."""
        logger.info(f"Initializing database: {self.settings.DATABASE_URL}")

        # Configure pool based on environment
        if self.settings.ENV == "production":
            pool_class = QueuePool
        else:
            pool_class = QueuePool

        self.engine = create_engine(
            self.settings.DATABASE_URL,
            echo=self.settings.DATABASE_ECHO,
            pool_class=pool_class,
            pool_size=self.settings.DATABASE_POOL_SIZE,
            max_overflow=self.settings.DATABASE_MAX_OVERFLOW,
            pool_pre_ping=True,  # Verify connections before using
        )

        # Create sessionmaker
        self.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )

        # Register event listeners
        self._register_listeners()

        # Create all tables (in production, use Alembic migrations)
        Base.metadata.create_all(bind=self.engine)
        logger.info("Database tables created successfully")

    def _register_listeners(self):
        """Register SQLAlchemy event listeners."""
        
        @event.listens_for(self.engine, "connect")
        def receive_connect(dbapi_conn, connection_record):
            """Enable PostgreSQL extensions on connection."""
            try:
                cursor = dbapi_conn.cursor()
                cursor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
                cursor.execute("CREATE EXTENSION IF NOT EXISTS btree_gin")
                cursor.close()
            except Exception as e:
                logger.warning(f"Could not enable PostgreSQL extensions: {e}")

    def close(self):
        """Close database connections."""
        if self.engine:
            self.engine.dispose()
            logger.info("Database connections closed")

    def get_db(self) -> Generator[Session, None, None]:
        """Dependency for FastAPI to get DB session."""
        db = self.SessionLocal()
        try:
            yield db
        finally:
            db.close()


# Global instance
_db_manager = None


def init_database(settings: Settings = None):
    """Initialize the global database manager."""
    global _db_manager
    if settings is None:
        settings = get_settings()
    _db_manager = DatabaseManager(settings)
    _db_manager.init_db()
    return _db_manager


def get_db_manager() -> DatabaseManager:
    """Get the global database manager."""
    if _db_manager is None:
        raise RuntimeError("Database not initialized. Call init_database() first.")
    return _db_manager


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency to get DB session."""
    return get_db_manager().get_db()


# Database utilities
def create_full_text_indexes(session: Session):
    """Create PostgreSQL full-text search indexes."""
    logger.info("Creating full-text search indexes...")

    # Service search vector
    session.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_service_search_vector
        ON services USING gin(to_tsvector('english', name || ' ' || COALESCE(description, '')))
    """))

    # Partner search vector
    session.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_partner_search_vector
        ON partners USING gin(to_tsvector('english', name || ' ' || COALESCE(city, '')))
    """))

    session.commit()
    logger.info("Full-text search indexes created")


def create_triggers(session: Session):
    """Create database triggers for automatic timestamp updates."""
    logger.info("Creating database triggers...")

    # Timestamp update trigger
    session.execute(text("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$ language 'plpgsql';
    """))

    # Create triggers for all tables with updated_at
    for table in ["partners", "services", "price_documents", "price_items", "service_mappings"]:
        session.execute(text(f"""
            DROP TRIGGER IF EXISTS {table}_updated_at ON {table};
            CREATE TRIGGER {table}_updated_at BEFORE UPDATE ON {table}
            FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """))

    session.commit()
    logger.info("Database triggers created")


# Alembic integration (for migrations)
def create_migration_command(message: str):
    """Create an Alembic migration."""
    import subprocess
    result = subprocess.run(
        ["alembic", "revision", "--autogenerate", "-m", message],
        capture_output=True,
        text=True
    )
    return result.stdout, result.stderr


def run_migrations():
    """Run pending Alembic migrations."""
    import subprocess
    result = subprocess.run(
        ["alembic", "upgrade", "head"],
        capture_output=True,
        text=True
    )
    return result.stdout, result.stderr