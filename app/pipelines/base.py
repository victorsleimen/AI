"""
Base Pipeline Module for BCAI Application

Provides a shared base class for all ETL pipelines to reduce code duplication.
Handles database connections, error handling, and common pipeline operations.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from datetime import timedelta
from functools import wraps

from sqlalchemy import text
from loguru import logger
from prefect import task, flow, get_run_logger

from app.core.config import settings
from app.core.database import DatabaseManager
from app.core.exceptions import DatabaseException, PipelineException, ErrorCode


def exponential_backoff(backoff_factor: float = 2.0):
    """Generate exponential backoff delay for retries."""
    return lambda retry_count: backoff_factor ** retry_count


class BasePipeline(ABC):
    """
    Abstract base class for all ETL pipelines.
    
    Provides common functionality:
    - Database manager initialization (singleton pattern)
    - Connection testing
    - Table creation/dropping
    - Error handling
    - Statistics tracking
    """
    
    # Override these in subclasses
    table_name: str = ""
    model_class: Any = None
    
    def __init__(self):
        """Initialize the pipeline with database managers."""
        self._source_db: Optional[DatabaseManager] = None
        self._target_db: Optional[DatabaseManager] = None
    
    @property
    def source_db(self) -> DatabaseManager:
        """Get or create source database manager (singleton)."""
        if self._source_db is None:
            self._source_db = DatabaseManager.get_instance(
                f"{self.table_name}_source",
                database_url=settings.source_database_url,
                pool_size=settings.db_pool_size,
                max_overflow=settings.db_max_overflow,
                pool_timeout=settings.db_pool_timeout,
                pool_recycle=settings.db_pool_recycle,
                pool_pre_ping=settings.db_pool_pre_ping
            )
        return self._source_db
    
    @property
    def target_db(self) -> DatabaseManager:
        """Get or create target database manager (singleton)."""
        if self._target_db is None:
            self._target_db = DatabaseManager.get_instance(
                f"{self.table_name}_target",
                database_url=settings.target_database_url,
                pool_size=settings.db_pool_size,
                max_overflow=settings.db_max_overflow,
                pool_timeout=settings.db_pool_timeout,
                pool_recycle=settings.db_pool_recycle,
                pool_pre_ping=settings.db_pool_pre_ping
            )
        return self._target_db
    
    @abstractmethod
    def get_query(self) -> str:
        """Get the extraction query for this pipeline."""
        pass
    
    @abstractmethod
    def transform_data(self, rows: List[Any], column_names: List[str]) -> List[Dict[str, Any]]:
        """Transform raw data rows into insertable records."""
        pass
    
    def test_connections(self) -> Dict[str, bool]:
        """Test database connections for both source and target."""
        results = {
            'source_connected': False,
            'target_connected': False
        }
        
        if not self.source_db.test_connection():
            raise DatabaseException(
                message=f"{self.table_name}: Source database connection test failed"
            )
        results['source_connected'] = True
        logger.info(f"{self.table_name}: Source database connection successful")
        
        if not self.target_db.test_connection():
            raise DatabaseException(
                message=f"{self.table_name}: Target database connection test failed"
            )
        results['target_connected'] = True
        logger.info(f"{self.table_name}: Target database connection successful")
        
        return results
    
    def create_table(self, drop_existing: bool = False) -> bool:
        """Create the target table."""
        from app.models.models import Base
        
        logger.info(f"{self.table_name}: Creating table in target database")
        
        try:
            if drop_existing and self.model_class:
                Base.metadata.drop_all(
                    bind=self.target_db.engine,
                    tables=[self.model_class.__table__]
                )
            
            Base.metadata.create_all(
                bind=self.target_db.engine,
                tables=[self.model_class.__table__]
            )
            logger.info(f"{self.table_name}: Table created successfully")
            return True
            
        except Exception as e:
            logger.error(f"{self.table_name}: Error creating table: {str(e)}")
            raise DatabaseException(
                message=f"Failed to create {self.table_name} table",
                original_exception=e
            )
    
    def extract_data(self, query: str) -> Dict[str, Any]:
        """Extract data from source database."""
        logger.info(f"{self.table_name}: Querying source database")
        
        try:
            with self.source_db.get_session() as session:
                result = session.execute(text(query))
                rows = result.fetchall()
                column_names = list(result.keys())
            
            logger.info(f"{self.table_name}: Retrieved {len(rows)} rows from source database")
            
            return {
                'rows': rows,
                'column_names': column_names,
                'count': len(rows)
            }
            
        except Exception as e:
            logger.error(f"{self.table_name}: Error extracting data: {str(e)}")
            raise DatabaseException(
                message=f"Failed to extract {self.table_name} data",
                original_exception=e
            )
    
    def load_data(
        self,
        records: List[Dict[str, Any]],
        batch_size: Optional[int] = None
    ) -> int:
        """Load data into target database using bulk insert."""
        if not records:
            logger.warning(f"{self.table_name}: No records to load")
            return 0
        
        batch_size = batch_size or settings.batch_size or 5000
        
        logger.info(
            f"{self.table_name}: Starting bulk insert of {len(records)} "
            f"records with batch_size={batch_size}"
        )
        
        try:
            with self.target_db.transaction() as session:
                inserted_count = self.target_db.bulk_insert(
                    model_class=self.model_class,
                    data=records,
                    batch_size=batch_size
                )
            
            logger.info(f"{self.table_name}: Bulk insert completed: {inserted_count} records")
            return inserted_count
            
        except Exception as e:
            logger.error(f"{self.table_name}: Error loading data: {str(e)}")
            raise DatabaseException(
                message=f"Failed to load {self.table_name} data",
                original_exception=e
            )


# ============== Prefect Task Decorators ==============

def create_pipeline_task(
    name: str,
    description: str,
    retries: int = 3,
    retry_delay: int = 5,
    tags: Optional[List[str]] = None
):
    """
    Factory function to create Prefect tasks with common configuration.
    
    Args:
        name: Task name
        description: Task description
        retries: Number of retries on failure
        retry_delay: Delay between retries in seconds
        tags: Tags for the task
    
    Returns:
        Configured Prefect task decorator
    """
    return task(
        name=name,
        description=description,
        retries=retries,
        retry_delay_seconds=retry_delay,
        tags=tags or ["pipeline"]
    )


# ============== Common Pipeline Tasks ==============

@task(
    name="test-database-connections",
    description="Test connectivity to source and target databases",
    retries=3,
    retry_delay_seconds=5,
    tags=["database", "connectivity"]
)
def test_database_connections_task(source_db: DatabaseManager, target_db: DatabaseManager) -> Dict[str, bool]:
    """
    Test database connections for both source and target databases.
    
    Returns:
        Dictionary with connection status for each database
    """
    logger.info("Testing database connections")
    
    results = {
        'source_connected': False,
        'target_connected': False
    }
    
    # Test source database
    if not source_db.test_connection():
        raise DatabaseException(
            message="Source database connection test failed"
        )
    results['source_connected'] = True
    logger.info("Source database connection successful")
    
    # Test target database
    if not target_db.test_connection():
        raise DatabaseException(
            message="Target database connection test failed"
        )
    results['target_connected'] = True
    logger.info("Target database connection successful")
    
    return results


@task(
    name="create-pipeline-table",
    description="Create table in target database",
    retries=2,
    retry_delay_seconds=10,
    tags=["database", "ddl"]
)
def create_pipeline_table_task(
    target_db: DatabaseManager,
    model_class: Any,
    drop_existing: bool = False
) -> bool:
    """
    Create the target table in the database.
    
    Args:
        target_db: Target database manager
        model_class: SQLAlchemy model class
        drop_existing: Whether to drop existing table
    
    Returns:
        True if table creation successful
    """
    from app.models.models import Base
    
    logger.info("Creating table in target database")
    
    try:
        if drop_existing:
            Base.metadata.drop_all(
                bind=target_db.engine,
                tables=[model_class.__table__]
            )
        
        Base.metadata.create_all(
            bind=target_db.engine,
            tables=[model_class.__table__]
        )
        logger.info("Table created successfully")
        return True
        
    except Exception as e:
        logger.error(f"Error creating table: {str(e)}")
        raise DatabaseException(
            message="Failed to create table",
            original_exception=e
        )


@task(
    name="extract-pipeline-data",
    description="Extract data from source database",
    retries=3,
    retry_delay_seconds=exponential_backoff(backoff_factor=2),
    tags=["database", "extraction"],
    cache_key_fn=lambda ctx: f"extract_{ctx.flow_run.name}",
    cache_expiration=timedelta(hours=1)
)
def extract_pipeline_data_task(
    source_db: DatabaseManager,
    query: str
) -> Dict[str, Any]:
    """
    Extract data from the source database.
    
    Args:
        source_db: Source database manager
        query: SQL query to execute
    
    Returns:
        Dictionary containing rows and column names
    """
    logger.info("Querying source database")
    
    try:
        with source_db.get_session() as session:
            result = session.execute(text(query))
            rows = result.fetchall()
            column_names = list(result.keys())
        
        logger.info(f"Retrieved {len(rows)} rows from source database")
        
        return {
            'rows': rows,
            'column_names': column_names,
            'count': len(rows)
        }
        
    except Exception as e:
        logger.error(f"Error extracting data: {str(e)}")
        raise DatabaseException(
            message="Failed to extract data from source database",
            original_exception=e
        )


@task(
    name="load-pipeline-data",
    description="Load data into target database",
    retries=3,
    retry_delay_seconds=5,
    tags=["database", "loading"]
)
def load_pipeline_data_task(
    target_db: DatabaseManager,
    model_class: Any,
    records: List[Dict[str, Any]],
    batch_size: Optional[int] = None
) -> int:
    """
    Load data into the target database using bulk insert.
    
    Args:
        target_db: Target database manager
        model_class: SQLAlchemy model class
        records: List of records to insert
        batch_size: Number of records per batch
    
    Returns:
        Number of records inserted
    """
    if not records:
        logger.warning("No records to load")
        return 0
    
    batch_size = batch_size or settings.batch_size or 5000
    
    logger.info(f"Starting bulk insert of {len(records)} records with batch_size={batch_size}")
    
    try:
        with target_db.transaction() as session:
            inserted_count = target_db.bulk_insert(
                model_class=model_class,
                data=records,
                batch_size=batch_size
            )
        
        logger.info(f"Bulk insert completed: {inserted_count} records")
        return inserted_count
        
    except Exception as e:
        logger.error(f"Error loading data: {str(e)}")
        raise DatabaseException(
            message="Failed to load data into target database",
            original_exception=e
        )
