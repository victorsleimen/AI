"""
Site Grades Pipeline Module with Prefect Integration

This module handles the extraction of site grades data from the source database
and insertion into PostgreSQL (site_grades table) using Prefect for orchestration.

Flow:
1. Test database connections
2. Create tables in target database
3. Extract data from source database
4. Transform and prepare records
5. Load data into target database

Features:
- Prefect task-based architecture
- Automatic retries with exponential backoff
- State management and caching
- Built-in monitoring and observability
- Database connection pooling
"""

from typing import List, Dict, Any, Optional
from datetime import timedelta

from sqlalchemy import text
from loguru import logger
from prefect import task, flow, get_run_logger
from prefect.tasks import task_input_hash

from app.core.config import settings
from app.core.queries import site_grades_qry
from app.models.models import SiteGrades, Base
from app.core.database import DatabaseManager
from app.core.exceptions import DatabaseException, PipelineException


# Initialize database managers with connection pooling (using singleton pattern)
source_db_manager = DatabaseManager.get_instance(
    "site_grades_source",
    database_url=settings.source_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping
)

target_db_manager = DatabaseManager.get_instance(
    "site_grades_target",
    database_url=settings.target_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping
)


@task(
    name="test-database-connections",
    description="Test connectivity to source and target databases",
    retries=3,
    retry_delay_seconds=5,
    tags=["database", "connectivity"]
)
def test_database_connections() -> Dict[str, bool]:
    """
    Test database connections for both source and target databases.
    
    Returns:
        Dictionary with connection status for each database
        
    Raises:
        DatabaseException: If any connection fails
    """
    logger.info("Testing database connections")
    
    results = {
        'source_connected': False,
        'target_connected': False
    }
    
    # Test source database
    if not source_db_manager.test_connection():
        raise DatabaseException(
            message="Source database connection test failed"
        )
    results['source_connected'] = True
    logger.info("Source database connection successful")
    
    # Test target database
    if not target_db_manager.test_connection():
        raise DatabaseException(
            message="Target database connection test failed"
        )
    results['target_connected'] = True
    logger.info("Target database connection successful")
    
    return results


@task(
    name="create-site-grades-table",
    description="Create site_grades table in target database",
    retries=2,
    retry_delay_seconds=10,
    tags=["database", "ddl"]
)
def create_site_grades_table() -> bool:
    """
    Create the site_grades table in the target database.
    Drops existing table and recreates it fresh.
    
    Returns:
        True if table creation successful
        
    Raises:
        DatabaseException: If table creation fails
    """
    logger.info("Creating site_grades table in target database")
    
    try:
        # Drop and recreate the site_grades table
        Base.metadata.drop_all(
            bind=target_db_manager.engine, 
            tables=[SiteGrades.__table__]
        )
        Base.metadata.create_all(
            bind=target_db_manager.engine, 
            tables=[SiteGrades.__table__]
        )
        logger.info("SiteGrades table created successfully")
        return True
        
    except Exception as e:
        logger.error(f"Error creating site_grades table: {str(e)}")
        raise DatabaseException(
            message="Failed to create site_grades table",
            original_exception=e
        )


@task(
    name="extract-site-grades-data",
    description="Extract site grades data from source database",
    retries=3,
    retry_delay_seconds=lambda retry_count: 2 ** retry_count,
    tags=["database", "extraction"],
    cache_key_fn=task_input_hash,
    cache_expiration=timedelta(hours=1)
)
def extract_site_grades_data() -> Dict[str, Any]:
    """
    Extract site grades data from the source database.
    
    Returns:
        Dictionary containing rows and column names
        
    Raises:
        DatabaseException: If extraction fails
    """
    logger.info("Querying source database for site grades")
    
    try:
        with source_db_manager.get_session() as source_session:
            result = source_session.execute(text(site_grades_qry))
            rows = result.fetchall()
            column_names = list(result.keys())
            
        logger.info(f"Retrieved {len(rows)} rows from source database")
        logger.debug(f"Column names: {column_names}")
        
        return {
            'rows': rows,
            'column_names': column_names,
            'count': len(rows)
        }
        
    except Exception as e:
        logger.error(f"Error extracting site grades data: {str(e)}")
        raise DatabaseException(
            message="Failed to extract site grades from source database",
            original_exception=e
        )


@task(
    name="transform-site-grades-data",
    description="Transform raw site grades data into insertable records",
    tags=["transformation"]
)
def transform_site_grades_data(
    rows: List[Any], 
    column_names: List[str]
) -> List[Dict[str, Any]]:
    """
    Transform raw database rows into site grades records for insertion.
    
    Args:
        rows: Raw query result rows
        column_names: Column names from query result
        
    Returns:
        List of prepared site grades records
    """
    logger.info(f"Transforming {len(rows)} site grades records")
    
    records = []
    
    for row in rows:
        record = {
            'id': row[0],
            'linkId': row[1],
            'timestamp': row[2],
            'availability': row[3],
            'ibDegradation': row[4],
            'obDegradation': row[5],
            'ibInstability': row[6],
            'obInstability': row[7],
            'upTime': row[8],
            'status': row[9],
            'performance': row[10],
            'congestion': row[11],
            'latency': row[12],
            'grade': row[13]
        }
        records.append(record)
    
    logger.info(f"Transformed {len(records)} site grades records")
    return records


@task(
    name="load-site-grades-data",
    description="Load site grades records into target database",
    retries=3,
    retry_delay_seconds=5,
    tags=["database", "loading"]
)
def load_site_grades_data(
    site_grades_records: List[Dict[str, Any]],
    batch_size: Optional[int] = None
) -> int:
    """
    Load site grades records into the target database using bulk insert.
    
    Args:
        site_grades_records: List of site grades records to insert
        batch_size: Number of records per batch (defaults to settings.batch_size)
        
    Returns:
        Number of records inserted
        
    Raises:
        DatabaseException: If insertion fails
    """
    if not site_grades_records:
        logger.warning("No site grades records to load")
        return 0
    
    # Use configured batch size if not provided
    batch_size = batch_size or settings.batch_size
    
    logger.info(f"Starting bulk insert of {len(site_grades_records)} site grades records with batch_size={batch_size}")
    
    try:
        with target_db_manager.transaction() as target_session:
            inserted_count = target_db_manager.bulk_insert(
                model_class=SiteGrades,
                data=site_grades_records,
                batch_size=batch_size
            )
        
        logger.info(f"Bulk insert completed: {inserted_count} records")
        return inserted_count
        
    except Exception as e:
        logger.error(f"Error loading site grades data: {str(e)}")
        raise DatabaseException(
            message="Failed to load site grades into target database",
            original_exception=e
        )


@flow(
    name="site-grades-pipeline",
    description="ETL pipeline for extracting and loading site grades data",
    retries=1,
    retry_delay_seconds=60,
    log_prints=True,
    timeout_seconds=3600  # 1 hour timeout
)
def run_site_grades_pipeline(
    batch_size: Optional[int] = None,
    skip_table_creation: bool = False
) -> Dict[str, Any]:
    """
    Run the site grades data pipeline with Prefect orchestration.
    
    This flow orchestrates the complete ETL process:
    1. Test database connections
    2. Create target table (optional)
    3. Extract data from source
    4. Transform data
    5. Load data to target
    
    Args:
        batch_size: Number of records to process per batch (defaults to settings.batch_size)
        skip_table_creation: Skip table creation if already exists
        
    Returns:
        Dictionary with pipeline execution statistics
        
    Raises:
        PipelineException: If pipeline execution fails
    """
    # Use configured batch size if not provided
    batch_size = batch_size or settings.batch_size
    
    logger.info(f"Starting site grades data pipeline with Prefect (batch_size={batch_size})")
    
    stats = {
        'rows_retrieved': 0,
        'rows_inserted': 0,
        'errors': [],
        'status': 'started'
    }
    
    try:
        # Step 1: Test database connections
        connection_status = test_database_connections()
        logger.info(f"Connection status: {connection_status}")
        
        # Step 2: Create target table
        if not skip_table_creation:
            create_site_grades_table()
        
        # Step 3: Extract data from source
        extraction_result = extract_site_grades_data()
        stats['rows_retrieved'] = extraction_result['count']
        
        if extraction_result['count'] == 0:
            logger.warning("No rows retrieved from source database")
            stats['status'] = 'completed_empty'
            return stats
        
        # Step 4: Transform data
        site_grades_records = transform_site_grades_data(
            rows=extraction_result['rows'],
            column_names=extraction_result['column_names']
        )
        
        # Step 5: Load data to target
        inserted_count = load_site_grades_data(
            site_grades_records=site_grades_records,
            batch_size=batch_size
        )
        stats['rows_inserted'] = inserted_count
        stats['status'] = 'completed'
        
        logger.info("Site grades data pipeline completed successfully")
        logger.info(f"Pipeline statistics: {stats}")
        
        return stats
        
    except DatabaseException as e:
        error_msg = f"Database error in site grades pipeline: {str(e)}"
        logger.error(error_msg)
        stats['errors'].append(error_msg)
        stats['status'] = 'failed'
        
        raise PipelineException(
            message="Site grades pipeline failed due to database error",
            original_exception=e
        )
        
    except Exception as e:
        error_msg = f"Unexpected error in site grades pipeline: {str(e)}"
        logger.error(error_msg)
        stats['errors'].append(error_msg)
        stats['status'] = 'failed'
        
        raise PipelineException(
            message="Site grades pipeline failed unexpectedly",
            original_exception=e
        )


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Site Grades Pipeline with Prefect')
    parser.add_argument(
        '--batch-size', 
        type=int, 
        default=None, 
        help=f'Batch size for bulk operations (default: {settings.batch_size})'
    )
    parser.add_argument(
        '--skip-table-creation',
        action='store_true',
        help='Skip table creation step'
    )
    args = parser.parse_args()
    
    logger.info("Starting site grades pipeline execution with Prefect")
    
    try:
        result = run_site_grades_pipeline(
            batch_size=args.batch_size,
            skip_table_creation=args.skip_table_creation
        )
        logger.info(f"Site grades pipeline execution completed: {result}")
    except Exception as e:
        logger.error(f"Site grades pipeline execution failed: {str(e)}")
        raise
