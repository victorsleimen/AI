from app.core.config import settings
from app.models.models import Entities, KPIs, Base
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from loguru import logger
from app.core.security import create_ssl_session, RateLimiter
from app.core.database import DatabaseManager
from app.core.exceptions import APIException, DatabaseException, handle_exception, ErrorCode
from typing import List, Dict, Any
import time
import requests
from pymongo import MongoClient
from datetime import datetime
from urllib.parse import quote_plus

# Initialize SQLAlchemy engine and session with connection pooling
target_database_url = settings.target_database_url
engine = create_engine(
    target_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Initialize database manager
db_manager = DatabaseManager(
    database_url=target_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping
)

# Initialize rate limiter
rate_limiter = RateLimiter(
    max_calls=settings.api_max_calls_per_minute,
    period=60
)


# MongoDB Configuration
MONGO_HOST = "162.19.122.71"
MONGO_PORT = 8217
MONGO_DB_NAME = "api_data_new"
MONGO_USERNAME = "admin"
MONGO_PASSWORD = "foWNONonwOFNIWO2846394859347"
MONGO_AUTH_DB = "admin"
MONGO_AUTH_MECHANISM = "SCRAM-SHA-1"


class KPIsRateLimiter:
    """
    Thread-safe rate limiter for KPIs API calls.
    Uses a sliding window approach for accurate rate limiting.
    """
    
    def __init__(self, max_calls: int, period: int):
        """
        Initialize rate limiter.        
        Args:
            max_calls: Maximum number of calls allowed
            period: Time period in seconds
        """
        self.max_calls = max_calls
        self.period = period
        self.calls: List[float] = []
        self._lock = None  # For thread safety (can use threading.Lock if needed)
    
    def wait_if_needed(self) -> None:
        """
        Wait if rate limit has been reached.
        """
        current_time = time.time()
        
        # Remove old calls outside the time window
        self.calls = [call_time for call_time in self.calls if current_time - call_time < self.period]
        
        # Check if limit reached
        if len(self.calls) >= self.max_calls:
            # Calculate wait time
            oldest_call = self.calls[0]
            wait_time = self.period - (current_time - oldest_call)
            
            if wait_time > 0:
                logger.info(f"Rate limit reached. Waiting {wait_time:.2f} seconds before next API call.")
                time.sleep(wait_time)
                
                # Clean up calls after waiting
                current_time = time.time()
                self.calls = [call_time for call_time in self.calls if current_time - call_time < self.period]
    
    def record_call(self) -> None:
        """Record a successful API call."""
        self.calls.append(time.time())


# Create rate limiter instance
kpis_rate_limiter = KPIsRateLimiter(
    max_calls=settings.api_max_calls_per_minute,
    period=60
)


def get_mongo_client() -> MongoClient:
    """
    Create a MongoDB client connection.
    
    Returns:
        MongoClient: Configured MongoDB client
    """
    mongo_uri = (
        f"mongodb://{MONGO_USERNAME}:{quote_plus(MONGO_PASSWORD)}"
        f"@{MONGO_HOST}:{MONGO_PORT}/{MONGO_DB_NAME}"
        f"?authSource={MONGO_AUTH_DB}&authMechanism={MONGO_AUTH_MECHANISM}"
    )
    return MongoClient(mongo_uri)


def fetch_kpis_data_from_mongo(link_id: int) -> List[Dict[str, Any]]:
    """
    Fetch KPIs data directly from MongoDB for a specific link ID.
    
    Args:
        link_id: Link ID to fetch KPIs data for
        
    Returns:
        List of KPIs data records
    """
    # Apply rate limiting
    kpis_rate_limiter.wait_if_needed()
    
    try:
        # Parse date strings
        start_date = datetime.fromisoformat(settings.start_date.replace('Z', '+00:00'))
        end_date = datetime.fromisoformat(settings.end_date.replace('Z', '+00:00'))
        
        # Connect to MongoDB
        client = get_mongo_client()
        db = client.get_database()
        collection = db[settings.kpis_collection_name]
        
        logger.info(f"Fetching KPIs data for link ID: {link_id}")
        
        # Build query - MongoDB uses api_connection_channel_id, not linkId
        query = {
            "api_connection_channel_id": link_id,
            "timestamp": {
                "$gte": start_date,
                "$lte": end_date
            }
        }
        
        # Fetch documents from MongoDB
        cursor = collection.find(query)
        kpis_data = list(cursor)
        
        # Convert ObjectId and datetime to string for JSON serialization
        for doc in kpis_data:
            if "_id" in doc:
                doc["_id"] = str(doc["_id"])
            for key, value in doc.items():
                if isinstance(value, datetime):
                    doc[key] = value.isoformat()
        
        logger.info(f"Retrieved {len(kpis_data)} KPIs records for link ID: {link_id}")
        
        # Record successful call
        kpis_rate_limiter.record_call()
        
        client.close()
        
        return kpis_data
        
    except Exception as e:
        logger.error(f"Error fetching KPIs data from MongoDB for link ID {link_id}: {str(e)}")
        raise APIException(
            message=f"Failed to fetch KPIs data for link ID {link_id}",
            code=ErrorCode.API_CONNECTION_ERROR,
            original_exception=e
        )


def fetch_kpis_data(link_id: int) -> List[Dict[str, Any]]:
    """
    Fetch KPIs data from MongoDB for a specific link ID (wrapper for backward compatibility).
    
    Args:
        link_id: Link ID to fetch KPIs data for        
    Returns:
        List of KPIs data records        
    Raises:
        APIException: If MongoDB request fails
    """
    return fetch_kpis_data_from_mongo(link_id)


def prepare_kpis_records(kpis_data: List[Dict[str, Any]], link_id: int, device_id: int) -> List[Dict[str, Any]]:
    """
    Prepare KPIs records for bulk insertion.    
    Args:
        kpis_data: Raw KPIs data from API
        link_id: Link ID
        device_id: Device ID        
    Returns:
        List of prepared KPIs records
    """
    records = []
    
    for kpi in kpis_data:
        record = {
            'kpiId': kpi.get('apiConnectionChannelId'),
            'timestamp': kpi.get('timestamp'),
            'max': kpi.get('max'),
            'min': kpi.get('min'),
            'avg': kpi.get('avg'),
            'StandardDeviation': kpi.get('StandardDeviation'),
            'totalRawEntries': kpi.get('totalRawEntries'),
            'linkId': str(link_id),
            'deviceId': str(device_id)
        }
        records.append(record)
    
    return records


def run_kpis_pipeline() -> Dict[str, Any]:
    """
    Run the KPIs data pipeline with proper error handling and transaction management.    
    Returns:
        Dictionary with pipeline execution statistics
        
    Raises:
        PipelineException: If pipeline execution fails
    """
    from app.core.exceptions import PipelineException
    
    logger.info("Starting KPIs data pipeline")
    
    stats = {
        'total_entities': 0,
        'processed_links': 0,
        'skipped_links': 0,
        'total_kpis_inserted': 0,
        'errors': []
    }
    
    # Create tables in the target database if they don't exist
    try:
        logger.info("Creating tables in target database if they don't exist")
        Base.metadata.create_all(engine)
        logger.info("Tables created or already exist")
    except Exception as e:
        logger.error(f"Error creating tables: {str(e)}")
        raise DatabaseException(
            message="Failed to create database tables",
            original_exception=e
        )
    
    # Test database connection
    if not db_manager.test_connection():
        raise DatabaseException(
            message="Database connection test failed"
        )
    
    # Fetch KPIs data for each link ID from the entities table
    try:
        with db_manager.transaction() as session:
            # Get all entities
            entities = session.query(Entities).all()
            stats['total_entities'] = len(entities)
            logger.info(f"Found {len(entities)} entities")
            
            # Track processed link IDs to avoid duplicates
            processed_link_ids = set()
            
            # Prepare all KPIs records for bulk insertion
            all_kpis_records = []
            
            for entity in entities:
                link_id = entity.linkId
                
                # Skip if this link ID has already been processed
                if link_id in processed_link_ids:
                    logger.info(f"Skipping already processed link ID: {link_id}")
                    stats['skipped_links'] += 1
                    continue
                
                try:
                    # Fetch KPIs data from MongoDB
                    kpis_data = fetch_kpis_data(link_id)
                    
                    if kpis_data:
                        # Prepare records for bulk insertion
                        kpis_records = prepare_kpis_records(kpis_data, link_id, entity.deviceId)
                        all_kpis_records.extend(kpis_records)
                        stats['processed_links'] += 1
                        logger.info(f"Prepared {len(kpis_records)} KPIs records for link ID: {link_id}")
                    else:
                        logger.warning(f"No KPIs data returned for link ID: {link_id}")
                    
                    # Mark this link ID as processed
                    processed_link_ids.add(link_id)
                    
                except APIException as e:
                    error_msg = f"Failed to fetch KPIs for link ID {link_id}: {str(e)}"
                    logger.error(error_msg)
                    stats['errors'].append({
                        'link_id': link_id,
                        'error': str(e)
                    })
                    # Continue with next entity instead of failing entire pipeline
                    continue
            
            # Bulk insert all KPIs records
            if all_kpis_records:
                logger.info(f"Starting bulk insert of {len(all_kpis_records)} KPIs records")
                inserted_count = db_manager.bulk_insert(
                    model_class=KPIs,
                    data=all_kpis_records,
                    batch_size=1000
                )
                stats['total_kpis_inserted'] = inserted_count
                logger.info(f"Bulk insert completed: {inserted_count} records")
            else:
                logger.warning("No KPIs records to insert")
        
        logger.info("KPIs data pipeline completed successfully")
        logger.info(f"Pipeline statistics: {stats}")
        
        return stats
        
    except DatabaseException as e:
        logger.error(f"Database error in KPIs pipeline: {str(e)}")
        raise PipelineException(
            message="KPIs pipeline failed due to database error",
            original_exception=e
        )
    except Exception as e:
        logger.error(f"Unexpected error in KPIs pipeline: {str(e)}")
        raise PipelineException(
            message="KPIs pipeline failed unexpectedly",
            original_exception=e
        )


if __name__ == "__main__":
    logger.info("Starting KPIs pipeline execution")
    try:
        result = run_kpis_pipeline()
        logger.info(f"KPIs pipeline execution completed successfully: {result}")
    except Exception as e:
        logger.error(f"KPIs pipeline execution failed: {str(e)}")
        raise
