"""
Base Pipeline Module for BCAI Application

Provides shared database utilities and base classes for all ETL pipelines.
Eliminates duplicate DatabaseManager initialization code across pipelines.
"""

from typing import Dict, Any, Optional, List
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from loguru import logger

from app.core.config import settings
from app.core.database import DatabaseManager
from app.core.exceptions import DatabaseException


# ============== Shared Database Engine Setup ==============

@lru_cache(maxsize=1)
def get_source_engine():
    """Get or create source database engine with connection pooling."""
    return create_engine(
        settings.source_database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=settings.db_pool_pre_ping
    )


@lru_cache(maxsize=1)
def get_target_engine():
    """Get or create target database engine with connection pooling."""
    return create_engine(
        settings.target_database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=settings.db_pool_pre_ping
    )


@lru_cache(maxsize=1)
def get_source_session_factory():
    """Get source database session factory."""
    return sessionmaker(autocommit=False, autoflush=False, bind=get_source_engine())


@lru_cache(maxsize=1)
def get_target_session_factory():
    """Get target database session factory."""
    return sessionmaker(autocommit=False, autoflush=False, bind=get_target_engine())


def get_source_session() -> Session:
    """Get a new source database session."""
    return get_source_session_factory()()


def get_target_session() -> Session:
    """Get a new target database session."""
    return get_target_session_factory()()


# ============== DatabaseManager Compatibility ==============

@lru_cache(maxsize=1)
def get_source_db_manager() -> DatabaseManager:
    """Get source database manager singleton."""
    return DatabaseManager.get_instance(
        "source_db",
        database_url=settings.source_database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=settings.db_pool_pre_ping
    )


@lru_cache(maxsize=1)
def get_target_db_manager() -> DatabaseManager:
    """Get target database manager singleton."""
    return DatabaseManager.get_instance(
        "target_db",
        database_url=settings.target_database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=settings.db_pool_pre_ping
    )


# ============== Common Pipeline Helpers ==============

def test_database_connections() -> Dict[str, bool]:
    """
    Test database connections for both source and target.
    
    Returns:
        Dictionary with connection status for each database
    """
    results = {'source_connected': False, 'target_connected': False}
    
    source_mgr = get_source_db_manager()
    if not source_mgr.test_connection():
        raise DatabaseException(message="Source database connection test failed")
    results['source_connected'] = True
    logger.info("Source database connection successful")
    
    target_mgr = get_target_db_manager()
    if not target_mgr.test_connection():
        raise DatabaseException(message="Target database connection test failed")
    results['target_connected'] = True
    logger.info("Target database connection successful")
    
    return results


def execute_query(session: Session, query: str) -> Dict[str, Any]:
    """
    Execute a query and return results.
    
    Args:
        session: Database session
        query: SQL query to execute
        
    Returns:
        Dictionary with rows, column_names, and count
    """
    result = session.execute(text(query))
    rows = result.fetchall()
    column_names = list(result.keys())
    return {
        'rows': rows,
        'column_names': column_names,
        'count': len(rows)
    }


def bulk_insert_records(
    session: Session,
    model_class: Any,
    records: List[Dict[str, Any]],
    batch_size: Optional[int] = None
) -> int:
    """
    Bulk insert records into database.
    
    Args:
        session: Database session
        model_class: SQLAlchemy model class
        records: List of records to insert
        batch_size: Number of records per batch
        
    Returns:
        Number of records inserted
    """
    if not records:
        return 0
    
    batch_size = batch_size or settings.batch_size or 1000
    inserted = 0
    
    for i in range(0, len(records), batch_size):
        batch = records[i:i + batch_size]
        session.bulk_insert_mappings(model_class, batch)
        session.commit()
        inserted += len(batch)
    
    return inserted
