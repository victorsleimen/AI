"""
Database utilities for BCAI application.
Provides transaction management, connection pooling, and bulk operations.
"""

from contextlib import contextmanager
from typing import Callable, TypeVar, Optional, Any, List, Dict
from functools import wraps
from sqlalchemy import create_engine, Engine, text
from sqlalchemy.orm import sessionmaker, Session, scoped_session
from sqlalchemy.pool import QueuePool, NullPool
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError
from loguru import logger
from app.core.exceptions import DatabaseException, ErrorCode, handle_exception

T = TypeVar('T')


class DatabaseManager:
    """
    Manages database connections and sessions with proper transaction handling.
    """
    
    _instances: Dict[str, 'DatabaseManager'] = {}
    
    def __init__(
        self,
        database_url: str,
        pool_size: int = 5,
        max_overflow: int = 10,
        pool_timeout: int = 30,
        pool_recycle: int = 3600,
        pool_pre_ping: bool = True,
        echo: bool = False
    ):
        """
        Initialize database manager with connection pooling.
        
        Args:
            database_url: Database connection URL
            pool_size: Number of connections to keep in pool
            max_overflow: Maximum overflow connections beyond pool_size
            pool_timeout: Seconds to wait for connection from pool
            pool_recycle: Seconds to recycle connections
            pool_pre_ping: Test connections before use
            echo: Log SQL statements
        """
        self.database_url = database_url
        self.engine: Optional[Engine] = None
        self.SessionLocal: Optional[sessionmaker] = None
        self.scoped_session_factory: Optional[scoped_session] = None
        
        # Pool configuration
        self.pool_size = pool_size
        self.max_overflow = max_overflow
        self.pool_timeout = pool_timeout
        self.pool_recycle = pool_recycle
        self.pool_pre_ping = pool_pre_ping
        self.echo = echo
        
        self._initialize_engine()
    
    def _initialize_engine(self) -> None:
        """Initialize SQLAlchemy engine with connection pooling."""
        try:
            self.engine = create_engine(
                self.database_url,
                poolclass=QueuePool,
                pool_size=self.pool_size,
                max_overflow=self.max_overflow,
                pool_timeout=self.pool_timeout,
                pool_recycle=self.pool_recycle,
                pool_pre_ping=self.pool_pre_ping,
                echo=self.echo
            )
            
            self.SessionLocal = sessionmaker(
                autocommit=False,
                autoflush=False,
                bind=self.engine
            )
            
            self.scoped_session_factory = scoped_session(self.SessionLocal)
            
            logger.info(
                f"Database engine initialized with pool_size={self.pool_size}, "
                f"max_overflow={self.max_overflow}"
            )
        except Exception as e:
            logger.error(f"Failed to initialize database engine: {str(e)}")
            raise DatabaseException(
                message="Failed to initialize database engine",
                code=ErrorCode.DATABASE_CONNECTION_ERROR,
                original_exception=e
            )
    
    @contextmanager
    def get_session(self) -> Session:
        """
        Context manager for database sessions with automatic cleanup.        
        Yields:
            SQLAlchemy Session object            
        Raises:
            DatabaseException: If session creation or cleanup fails
        """
        session = None
        try:
            session = self.SessionLocal()
            yield session
        except Exception as e:
            if session:
                session.rollback()
            logger.error(f"Session error: {str(e)}")
            raise handle_exception(e)
        finally:
            if session:
                session.close()
    
    @contextmanager
    def transaction(self) -> Session:
        """
        Context manager for database transactions with automatic commit/rollback.        
        Yields:
            SQLAlchemy Session object            
        Raises:
            DatabaseException: If transaction fails
        """
        session = None
        try:
            session = self.SessionLocal()
            yield session
            session.commit()
            logger.debug("Transaction committed successfully")
        except Exception as e:
            if session:
                session.rollback()
            logger.error(f"Transaction rolled back due to error: {str(e)}")
            raise handle_exception(e)
        finally:
            if session:
                session.close()
    
    def bulk_insert(
        self,
        model_class: Any,
        data: List[Dict[str, Any]],
        batch_size: int = 1000,
        return_defaults: bool = False
    ) -> int:
        """
        Perform bulk insert operation with batching.        
        Args:
            model_class: SQLAlchemy model class
            data: List of dictionaries containing data to insert
            batch_size: Number of records to insert per batch
            return_defaults: Whether to return generated defaults            
        Returns:
            Number of records inserted            
        Raises:
            DatabaseException: If bulk insert fails
        """
        if not data:
            logger.warning("No data provided for bulk insert")
            return 0
        
        total_inserted = 0
        
        try:
            with self.transaction() as session:
                # Process in batches
                for i in range(0, len(data), batch_size):
                    batch = data[i:i + batch_size]
                    session.bulk_insert_mappings(
                        model_class,
                        batch,
                        return_defaults=return_defaults
                    )
                    total_inserted += len(batch)
                    logger.debug(f"Inserted batch {i//batch_size + 1}: {len(batch)} records")
                
                logger.info(f"Bulk insert completed: {total_inserted} records")
                return total_inserted
                
        except IntegrityError as e:
            logger.error(f"Integrity error during bulk insert: {str(e)}")
            raise DatabaseException(
                message="Bulk insert failed due to constraint violation",
                code=ErrorCode.DATABASE_CONSTRAINT_ERROR,
                original_exception=e
            )
        except SQLAlchemyError as e:
            logger.error(f"SQLAlchemy error during bulk insert: {str(e)}")
            raise DatabaseException(
                message="Bulk insert failed",
                code=ErrorCode.DATABASE_QUERY_ERROR,
                original_exception=e
            )
    
    def bulk_update(
        self,
        model_class: Any,
        data: List[Dict[str, Any]],
        batch_size: int = 1000
    ) -> int:
        """
        Perform bulk update operation with batching.        
        Args:
            model_class: SQLAlchemy model class
            data: List of dictionaries containing data to update
            batch_size: Number of records to update per batch            
        Returns:
            Number of records updated            
        Raises:
            DatabaseException: If bulk update fails
        """
        if not data:
            logger.warning("No data provided for bulk update")
            return 0
        
        total_updated = 0
        
        try:
            with self.transaction() as session:
                # Process in batches
                for i in range(0, len(data), batch_size):
                    batch = data[i:i + batch_size]
                    session.bulk_update_mappings(model_class, batch)
                    total_updated += len(batch)
                    logger.debug(f"Updated batch {i//batch_size + 1}: {len(batch)} records")
                
                logger.info(f"Bulk update completed: {total_updated} records")
                return total_updated
                
        except SQLAlchemyError as e:
            logger.error(f"Error during bulk update: {str(e)}")
            raise DatabaseException(
                message="Bulk update failed",
                code=ErrorCode.DATABASE_QUERY_ERROR,
                original_exception=e
            )
    
    def execute_raw_sql(
        self,
        sql: str,
        params: Optional[Dict[str, Any]] = None
    ) -> List[Any]:
        """
        Execute raw SQL query safely.        
        Args:
            sql: SQL query string
            params: Query parameters            
        Returns:
            List of result rows            
        Raises:
            DatabaseException: If query execution fails
        """
        try:
            with self.get_session() as session:
                result = session.execute(text(sql), params or {})
                return result.fetchall()
        except SQLAlchemyError as e:
            logger.error(f"Error executing raw SQL: {str(e)}")
            raise DatabaseException(
                message="Raw SQL execution failed",
                code=ErrorCode.DATABASE_QUERY_ERROR,
                original_exception=e
            )
    
    def test_connection(self) -> bool:
        """
        Test database connection.        
        Returns:
            True if connection is successful, False otherwise
        """
        try:
            with self.get_session() as session:
                session.execute(text("SELECT 1"))
            logger.info("Database connection test successful")
            return True
        except Exception as e:
            logger.error(f"Database connection test failed: {str(e)}")
            return False
    
    def close(self) -> None:
        """Close database engine and dispose of connections."""
        if self.engine:
            self.engine.dispose()
            logger.info("Database engine disposed")
    
    @classmethod
    def get_instance(cls, name: str, **kwargs) -> 'DatabaseManager':
        """
        Get or create a DatabaseManager instance (singleton pattern).        
        Args:
            name: Instance name
            **kwargs: DatabaseManager initialization parameters            
        Returns:
            DatabaseManager instance
        """
        if name not in cls._instances:
            cls._instances[name] = cls(**kwargs)
        return cls._instances[name]
    
    @classmethod
    def close_all(cls) -> None:
        """Close all DatabaseManager instances."""
        for instance in cls._instances.values():
            instance.close()
        cls._instances.clear()


def with_transaction(func: Callable[..., T]) -> Callable[..., T]:
    """
    Decorator to wrap a function in a database transaction.    
    Args:
        func: Function to wrap        
    Returns:
        Wrapped function with transaction management
    """
    @wraps(func)
    def wrapper(*args, **kwargs) -> T:
        # Get database manager from kwargs or create default
        db_manager = kwargs.get('db_manager')
        if not db_manager:
            raise DatabaseException(
                message="Database manager not provided to transactional function",
                code=ErrorCode.DATABASE_CONNECTION_ERROR
            )
        
        try:
            with db_manager.transaction() as session:
                kwargs['session'] = session
                result = func(*args, **kwargs)
                return result
        except Exception as e:
            logger.error(f"Transactional function {func.__name__} failed: {str(e)}")
            raise handle_exception(e)
    
    return wrapper


def with_retry(
    max_retries: int = 3,
    backoff_factor: float = 1.0,
    retry_on: tuple = (OperationalError,)
) -> Callable:
    """
    Decorator to retry database operations on specific exceptions.    
    Args:
        max_retries: Maximum number of retry attempts
        backoff_factor: Multiplier for exponential backoff
        retry_on: Tuple of exception types to retry on
        
    Returns:
        Decorator function
    """
    import time
    
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None
            
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except retry_on as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        wait_time = backoff_factor * (2 ** attempt)
                        logger.warning(
                            f"Attempt {attempt + 1}/{max_retries} failed for {func.__name__}. "
                            f"Retrying in {wait_time:.2f}s... Error: {str(e)}"
                        )
                        time.sleep(wait_time)
                    else:
                        logger.error(
                            f"All {max_retries} attempts failed for {func.__name__}"
                        )
            
            raise DatabaseException(
                message=f"Operation failed after {max_retries} attempts",
                code=ErrorCode.DATABASE_TIMEOUT_ERROR,
                original_exception=last_exception
            )
        
        return wrapper
    
    return decorator
