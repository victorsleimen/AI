from app.core.config import settings
from app.core.queries import entities_qry
from app.models.models import Entities, Base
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


def prepare_entity_records(rows: List[Any], column_names: List[str]) -> List[Dict[str, Any]]:
    """
    Prepare entity records for bulk insertion.    
    Args:
        rows: Query result rows
        column_names: Column names from query result        
    Returns:
        List of prepared entity records
    """
    records = []
    
    for row in rows:
        record = {
            'id': row[0],
            'customerId': row[1],
            'customerName': row[2],
            'networkId': row[3],
            'networkName': row[4],
            'networkType': row[5],
            'siteId': row[6],
            'siteName': row[7],
            'siteType': row[8],
            'siteCountry': row[9],
            'siteCity': row[10],
            'siteLatitude': row[11],
            'siteLongitude': row[12],
            'linkId': row[13],
            'linkName': row[14],
            'linkType': row[15],
            'deviceId': row[16],
            'deviceApi': row[17],
            'deviceApiId': row[18],
            'deviceSource': row[19],
            'kpiId': row[20],
            'kpiChannelNb': row[21],
            'kpiCategory': row[22],
            'kpiSubtype1': row[23],
            'kpiSubtype2': row[24],
            'kpiSubtype3': row[25],
            'kpiSubtype4': row[26],
            'kpiUnit': row[27] if len(row) > 27 else None
        }
        records.append(record)
    
    return records


def run_entities_pipeline() -> Dict[str, Any]:
    """
    Run the entities data pipeline with proper error handling and transaction management.    
    Returns:
        Dictionary with pipeline execution statistics        
    Raises:
        PipelineException: If pipeline execution fails
    """
    logger.info("Starting entities data pipeline")
    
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
        # Use drop_all only for entities table, not all tables
        Base.metadata.drop_all(bind=target_db_manager.engine, tables=[Entities.__table__])
        Base.metadata.create_all(bind=target_db_manager.engine, tables=[Entities.__table__])
        logger.info("Entities table created successfully")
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
            result = source_session.execute(text(entities_qry))
            rows = result.fetchall()
            column_names = list(result.keys())
            stats['rows_retrieved'] = len(rows)
            logger.info(f"Column names: {column_names}")
            logger.info(f"Retrieved {len(rows)} rows from source database")
        
        if not rows:
            logger.warning("No rows retrieved from source database")
            return stats
        
        # Prepare records for bulk insertion
        logger.info("Preparing entity records for bulk insertion")
        entity_records = prepare_entity_records(rows, column_names)
        
        # Bulk insert into target database
        logger.info(f"Starting bulk insert of {len(entity_records)} entity records")
        with target_db_manager.transaction() as target_session:
            inserted_count = target_db_manager.bulk_insert(
                model_class=Entities,
                data=entity_records,
                batch_size=1000
            )
            stats['rows_inserted'] = inserted_count
            logger.info(f"Bulk insert completed: {inserted_count} records")
        
        logger.info("Entities data pipeline completed successfully")
        logger.info(f"Pipeline statistics: {stats}")
        
        return stats
        
    except DatabaseException as e:
        logger.error(f"Database error in entities pipeline: {str(e)}")
        raise PipelineException(
            message="Entities pipeline failed due to database error",
            original_exception=e
        )
    except Exception as e:
        logger.error(f"Unexpected error in entities pipeline: {str(e)}")
        raise PipelineException(
            message="Entities pipeline failed unexpectedly",
            original_exception=e
        )


if __name__ == "__main__":
    logger.info("Starting entities pipeline execution")
    try:
        result = run_entities_pipeline()
        logger.info(f"Entities pipeline execution completed successfully: {result}")
    except Exception as e:
        logger.error(f"Entities pipeline execution failed: {str(e)}")
        raise
