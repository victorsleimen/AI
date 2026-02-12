from app.core.config import settings
from app.core.queries import site_grades_qry
from app.models.models import SiteGrades, Base
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from loguru import logger
from app.core.database import DatabaseManager
from app.core.exceptions import DatabaseException, PipelineException, handle_exception
from typing import List, Dict, Any

# Initialize database managers with connection pooling
source_db_manager = DatabaseManager(
    database_url=settings.source_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping
)

target_db_manager = DatabaseManager(
    database_url=settings.target_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping
)


def prepare_site_grades_records(rows: List[Any], column_names: List[str]) -> List[Dict[str, Any]]:
    """
    Prepare site grades records for bulk insertion.    
    Args:
        rows: Query result rows
        column_names: Column names from query result        
    Returns:
        List of prepared site grades records
    """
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
    
    return records


def run_site_grades_pipeline() -> Dict[str, Any]:
    """
    Run the site grades data pipeline with proper error handling and transaction management.    
    Returns:
        Dictionary with pipeline execution statistics        
    Raises:
        PipelineException: If pipeline execution fails
    """
    logger.info("Starting site grades data pipeline")
    
    stats = {
        'rows_retrieved': 0,
        'rows_inserted': 0,
        'errors': []
    }
    
    # Test database connections
    if not source_db_manager.test_connection():
        raise DatabaseException(
            message="Source database connection test failed"
        )
    
    if not target_db_manager.test_connection():
        raise DatabaseException(
            message="Target database connection test failed"
        )
    
    # Create tables in the target database
    try:
        logger.info("Creating tables in target database")
        # Use drop_all only for site_grades table, not all tables
        Base.metadata.drop_all(bind=target_db_manager.engine, tables=[SiteGrades.__table__])
        Base.metadata.create_all(bind=target_db_manager.engine, tables=[SiteGrades.__table__])
        logger.info("SiteGrades table created successfully")
    except Exception as e:
        logger.error(f"Error creating tables: {str(e)}")
        raise DatabaseException(
            message="Failed to create database tables",
            original_exception=e
        )
    
    # Query source database and insert into target
    try:
        # Query source database
        logger.info("Querying source database")
        with source_db_manager.get_session() as source_session:
            result = source_session.execute(text(site_grades_qry))
            rows = result.fetchall()
            column_names = list(result.keys())
            stats['rows_retrieved'] = len(rows)
            logger.info(f"Column names: {column_names}")
            logger.info(f"Retrieved {len(rows)} rows from source database")
        
        if not rows:
            logger.warning("No rows retrieved from source database")
            return stats
        
        # Prepare records for bulk insertion
        logger.info("Preparing site grades records for bulk insertion")
        site_grades_records = prepare_site_grades_records(rows, column_names)
        
        # Bulk insert into target database
        logger.info(f"Starting bulk insert of {len(site_grades_records)} site grades records")
        with target_db_manager.transaction() as target_session:
            inserted_count = target_db_manager.bulk_insert(
                model_class=SiteGrades,
                data=site_grades_records,
                batch_size=1000
            )
            stats['rows_inserted'] = inserted_count
            logger.info(f"Bulk insert completed: {inserted_count} records")
        
        logger.info("Site grades data pipeline completed successfully")
        logger.info(f"Pipeline statistics: {stats}")
        
        return stats
        
    except DatabaseException as e:
        logger.error(f"Database error in site grades pipeline: {str(e)}")
        raise PipelineException(
            message="Site grades pipeline failed due to database error",
            original_exception=e
        )
    except Exception as e:
        logger.error(f"Unexpected error in site grades pipeline: {str(e)}")
        raise PipelineException(
            message="Site grades pipeline failed unexpectedly",
            original_exception=e
        )


if __name__ == "__main__":
    logger.info("Starting site grades pipeline execution")
    try:
        result = run_site_grades_pipeline()
        logger.info(f"Site grades pipeline execution completed successfully: {result}")
    except Exception as e:
        logger.error(f"Site grades pipeline execution failed: {str(e)}")
        raise
