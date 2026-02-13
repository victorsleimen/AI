"""
KPIs Pipeline Module

This module handles the extraction of KPI data from the KPIs API endpoint
and insertion into PostgreSQL (kpis table).

Flow:
1. Get list of unique link_ids from entities table
2. For each link_id, fetch KPIs from API endpoint
3. Store KPIs records in PostgreSQL kpis table

Features:
- Rate limiting with token bucket algorithm
- Exponential backoff retry logic
- Connection pooling for HTTP requests
- Deduplication using upsert logic
- Database indexes for query optimization
- Batch processing for large data volumes
- Production-ready error handling
"""

import httpx
import asyncio
import time
from typing import List, Dict, Any, Optional
from datetime import datetime
from contextlib import asynccontextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from loguru import logger

from app.core.config import settings
from app.models.models import Entities, KPIs, Base
from app.core.database import DatabaseManager
from app.core.exceptions import APIException, DatabaseException, ErrorCode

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


class RateLimiter:
    """
    Token bucket rate limiter for API calls.
    
    Implements a token bucket algorithm to control the rate of API requests.
    Allows for burst requests up to a maximum capacity.
    """
    
    def __init__(
        self,
        rate_per_second: float = 0.133,  # ~8 calls per minute
        burst_capacity: int = 3
    ):
        self.rate_per_second = rate_per_second
        self.burst_capacity = burst_capacity
        self.tokens = burst_capacity
        self.last_update = time.monotonic()
        self._lock = asyncio.Lock()
    
    async def acquire(self) -> None:
        """
        Acquire a token from the bucket, waiting if necessary.
        Uses async locking for thread safety.
        """
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self.last_update
            
            # Add tokens based on elapsed time
            self.tokens = min(
                self.burst_capacity,
                self.tokens + elapsed * self.rate_per_second
            )
            self.last_update = now
            
            if self.tokens < 1:
                # Calculate wait time
                wait_time = (1 - self.tokens) / self.rate_per_second
                logger.debug(f"Rate limiter: waiting {wait_time:.2f}s")
                await asyncio.sleep(wait_time)
                self.tokens = 0
            else:
                self.tokens -= 1


class KPIsAPIClient:
    """
    HTTP client for fetching KPI data from the API endpoint.
    
    Features:
    - Connection pooling with httpx
    - Rate limiting
    - Exponential backoff retry logic
    - SSL/TLS support
    """
    
    def __init__(self):
        self.base_url = settings.kpis_api_url
        self.timeout = settings.api_timeout
        self.max_retries = settings.api_max_retries
        self.retry_delay = settings.api_retry_delay
        self.retry_multiplier = settings.api_retry_multiplier
        self.api_token = settings.api_token
        
        # Initialize rate limiter
        self.rate_limiter = RateLimiter(
            rate_per_second=settings.rate_limit_per_second,
            burst_capacity=settings.rate_limit_burst
        )
        
        # SSL configuration
        self.verify_ssl = settings.ssl_verify
        self.ssl_ca_bundle_path = settings.ssl_ca_bundle_path
        
        # HTTP client will be created per session
        self._client: Optional[httpx.AsyncClient] = None
    
    async def __aenter__(self):
        """Async context manager entry."""
        # Configure SSL verification
        verify_ssl = self.verify_ssl
        if verify_ssl and self.ssl_ca_bundle_path:
            # Use custom CA bundle if provided
            import os
            ca_path = self.ssl_ca_bundle_path
            if os.path.exists(ca_path):
                verify_ssl = ca_path
                logger.debug(f"Using custom CA bundle: {ca_path}")
            else:
                logger.warning(f"CA bundle not found at {ca_path}, using default verification")
        
        # Configure headers
        headers = {}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
            logger.debug("API token configured for authentication")
        
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            verify=verify_ssl,
            headers=headers,
            limits=httpx.Limits(
                max_keepalive_connections=5,
                max_connections=10,
                keepalive_expiry=30.0
            )
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._client:
            await self._client.aclose()
    
    def _build_url(
        self,
        link_id: int,
        start_date: str,
        end_date: str,
        collection_name: str = "1hour"
    ) -> str:
        """
        Build the API URL with query parameters.
        
        Args:
            link_id: Link ID to fetch KPIs for
            start_date: Start date in ISO format
            end_date: End date in ISO format
            collection_name: MongoDB collection name
            
        Returns:
            Complete URL with query parameters
        """
        params = {
            "collectionName": collection_name,
            "startDate": start_date,
            "endDate": end_date,
            "linkIds": link_id
        }
        
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{self.base_url}?{query_string}"
    
    async def fetch_kpis_for_link(
        self,
        link_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Fetch KPI data for a specific link ID with retry logic.
        
        Args:
            link_id: Link ID to fetch KPIs for
            start_date: Start date (defaults to settings)
            end_date: End date (defaults to settings)
            
        Returns:
            List of KPI data records
            
        Raises:
            APIException: If all retries fail
        """
        if not self._client:
            raise APIException(
                message="HTTP client not initialized. Use async context manager.",
                code=ErrorCode.API_CONNECTION_ERROR
            )
        
        # Use configured dates if not provided
        start_date = start_date or settings.start_date
        end_date = end_date or settings.end_date
        
        url = self._build_url(link_id, start_date, end_date)
        
        # Apply rate limiting
        if settings.rate_limit_enabled:
            await self.rate_limiter.acquire()
        
        last_exception = None
        current_delay = self.retry_delay
        
        for attempt in range(self.max_retries + 1):
            try:
                logger.debug(f"Fetching KPIs for link_id={link_id}, attempt {attempt + 1}")
                
                response = await self._client.get(url)
                response.raise_for_status()
                
                data = response.json()
                
                # Handle different response formats
                if isinstance(data, list):
                    kpis_data = data
                elif isinstance(data, dict):
                    # Try common response wrapper patterns
                    kpis_data = data.get('data', data.get('results', data.get('kpis', [data])))
                else:
                    kpis_data = []
                
                logger.info(f"Retrieved {len(kpis_data)} KPI records for link_id={link_id}")
                return kpis_data
                
            except httpx.HTTPStatusError as e:
                last_exception = e
                status_code = e.response.status_code
                
                # Don't retry on client errors (4xx) except 429 (rate limit)
                if 400 <= status_code < 500 and status_code != 429:
                    logger.error(f"Client error {status_code} for link_id={link_id}: {e}")
                    raise APIException(
                        message=f"API returned client error {status_code}",
                        code=ErrorCode.API_CONNECTION_ERROR,
                        original_exception=e
                    )
                
                logger.warning(
                    f"HTTP error {status_code} for link_id={link_id}, "
                    f"attempt {attempt + 1}/{self.max_retries + 1}"
                )
                
            except httpx.TimeoutException as e:
                last_exception = e
                logger.warning(
                    f"Timeout for link_id={link_id}, "
                    f"attempt {attempt + 1}/{self.max_retries + 1}"
                )
                
            except httpx.RequestError as e:
                last_exception = e
                logger.warning(
                    f"Request error for link_id={link_id}: {e}, "
                    f"attempt {attempt + 1}/{self.max_retries + 1}"
                )
            
            # Wait before retry (exponential backoff)
            if attempt < self.max_retries:
                logger.debug(f"Retrying in {current_delay:.2f}s...")
                await asyncio.sleep(current_delay)
                current_delay *= self.retry_multiplier
        
        # All retries exhausted
        logger.error(f"All retries exhausted for link_id={link_id}")
        raise APIException(
            message=f"Failed to fetch KPIs for link_id={link_id} after {self.max_retries + 1} attempts",
            code=ErrorCode.API_CONNECTION_ERROR,
            original_exception=last_exception
        )


def prepare_kpis_records(
    kpis_data: List[Dict[str, Any]],
    link_id: int,
    device_id: Optional[int] = None,
    kpi_id: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Prepare KPIs records for bulk insertion.
    
    Args:
        kpis_data: Raw KPIs data from API
        link_id: Link ID from entities table
        device_id: Device ID (optional, extracted from data if not provided)
        kpi_id: KPI ID (optional, extracted from data if not provided)
        
    Returns:
        List of prepared KPIs records
    """
    records = []
    
    def safe_float(value, default=None):
        if value is None:
            return default
        try:
            return float(value)
        except (ValueError, TypeError):
            return default
    
    def safe_int(value, default=None):
        if value is None:
            return default
        try:
            return int(value)
        except (ValueError, TypeError):
            return default
    
    for kpi in kpis_data:
        # Extract timestamp - handle various formats
        timestamp = kpi.get('timestamp') or kpi.get('Timestamp') or kpi.get('date')
        if isinstance(timestamp, str):
            try:
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            except ValueError:
                logger.warning(f"Invalid timestamp format: {timestamp}")
                continue
        elif isinstance(timestamp, (int, float)):
            # Unix timestamp
            try:
                timestamp = datetime.fromtimestamp(timestamp)
            except (ValueError, OSError):
                logger.warning(f"Invalid Unix timestamp: {timestamp}")
                continue
        
        if timestamp is None:
            logger.warning(f"Missing timestamp in KPI record, skipping")
            continue
        
        # Extract IDs from data if not provided
        record_link_id = kpi.get('linkId') or kpi.get('link_id') or link_id
        record_device_id = kpi.get('deviceId') or kpi.get('device_id') or device_id
        record_kpi_id = kpi.get('kpiId') or kpi.get('kpi_id') or kpi_id
        
        record = {
            'kpiId': safe_int(record_kpi_id),
            'timestamp': timestamp,
            'max': safe_float(kpi.get('max') or kpi.get('Max')),
            'min': safe_float(kpi.get('min') or kpi.get('Min')),
            'avg': safe_float(kpi.get('avg') or kpi.get('Avg') or kpi.get('average')),
            'StandardDeviation': safe_float(
                kpi.get('StandardDeviation') or 
                kpi.get('standardDeviation') or 
                kpi.get('std_dev')
            ),
            'totalRawEntries': safe_int(
                kpi.get('totalRawEntries') or 
                kpi.get('total_raw_entries') or
                kpi.get('count')
            ),
            'linkId': str(record_link_id),
            'deviceId': str(record_device_id) if record_device_id else None
        }
        
        # Validate required fields
        if record['kpiId'] is None:
            logger.warning(f"Skipping record with missing kpiId")
            continue
        
        records.append(record)
    
    return records


def create_kpis_indexes():
    """
    Create database indexes for the kpis table to optimize queries.
    Handles VARCHAR column types.
    """
    indexes = [
        # Index for link-based queries
        "CREATE INDEX IF NOT EXISTS idx_kpis_link_id ON kpis (\"linkId\")",
        # Index for timestamp-based queries
        "CREATE INDEX IF NOT EXISTS idx_kpis_timestamp ON kpis (\"timestamp\")",
        # Index for device-based queries
        "CREATE INDEX IF NOT EXISTS idx_kpis_device_id ON kpis (\"deviceId\")",
        # Composite index for common query patterns
        "CREATE INDEX IF NOT EXISTS idx_kpis_link_timestamp ON kpis (\"linkId\", \"timestamp\")",
        "CREATE INDEX IF NOT EXISTS idx_kpis_device_timestamp ON kpis (\"deviceId\", \"timestamp\")"
    ]
    
    with db_manager.get_session() as session:
        for index_sql in indexes:
            try:
                session.execute(text(index_sql))
                session.commit()
                logger.debug(f"Created index: {index_sql.split('INDEX')[1].split('ON')[0].strip()}")
            except Exception as e:
                logger.debug(f"Index creation note: {str(e)}")
        
        # Try to create unique index for deduplication
        try:
            unique_index_sql = """CREATE UNIQUE INDEX IF NOT EXISTS idx_kpis_unique 
                                  ON kpis ("kpiId", "timestamp", "deviceId")"""
            session.execute(text(unique_index_sql))
            session.commit()
            logger.info("Created unique index for deduplication")
        except Exception as e:
            logger.debug(f"Unique index creation note: {str(e)}")
    
    logger.info("Database indexes created/verified")


def bulk_upsert_kpis(records: List[Dict[str, Any]], batch_size: int = 1000) -> int:
    """
    Perform bulk upsert (insert or update) operation with batching.
    This prevents duplicate records by using ON CONFLICT logic.
    
    Args:
        records: List of KPI records to upsert
        batch_size: Number of records to process per batch
        
    Returns:
        Number of records processed
    """
    if not records:
        logger.warning("No records provided for upsert")
        return 0
    
    total_processed = 0
    
    with db_manager.get_session() as session:
        for i in range(0, len(records), batch_size):
            batch = records[i:i + batch_size]
            
            try:
                # Use raw SQL for upsert to handle VARCHAR columns properly
                for record in batch:
                    # Try with unique constraint first
                    upsert_sql = text("""
                        INSERT INTO kpis ("kpiId", "timestamp", "max", "min", "avg", "StandardDeviation", "totalRawEntries", "linkId", "deviceId")
                        VALUES (:kpiId, :timestamp, :max, :min, :avg, :StandardDeviation, :totalRawEntries, :linkId, :deviceId)
                        ON CONFLICT ON CONSTRAINT idx_kpis_unique 
                        DO UPDATE SET
                            "max" = EXCLUDED."max",
                            "min" = EXCLUDED."min",
                            "avg" = EXCLUDED."avg",
                            "StandardDeviation" = EXCLUDED."StandardDeviation",
                            "totalRawEntries" = EXCLUDED."totalRawEntries",
                            "linkId" = EXCLUDED."linkId"
                    """)
                    session.execute(upsert_sql, record)
                
                session.commit()
                total_processed += len(batch)
                logger.debug(f"Upserted batch {i//batch_size + 1}: {len(batch)} records")
                
            except Exception as e:
                session.rollback()
                logger.warning(f"Batch upsert failed, trying individual records: {str(e)}")
                
                # Try individual inserts for this batch
                for record in batch:
                    try:
                        upsert_sql = text("""
                            INSERT INTO kpis ("kpiId", "timestamp", "max", "min", "avg", "StandardDeviation", "totalRawEntries", "linkId", "deviceId")
                            VALUES (:kpiId, :timestamp, :max, :min, :avg, :StandardDeviation, :totalRawEntries, :linkId, :deviceId)
                            ON CONFLICT ON CONSTRAINT idx_kpis_unique 
                            DO UPDATE SET
                                "max" = EXCLUDED."max",
                                "min" = EXCLUDED."min",
                                "avg" = EXCLUDED."avg",
                                "StandardDeviation" = EXCLUDED."StandardDeviation",
                                "totalRawEntries" = EXCLUDED."totalRawEntries",
                                "linkId" = EXCLUDED."linkId"
                        """)
                        session.execute(upsert_sql, record)
                        session.commit()
                        total_processed += 1
                    except Exception as inner_e:
                        if "constraint" in str(inner_e).lower() or "idx_kpis_unique" in str(inner_e).lower():
                            try:
                                insert_sql = text("""
                                    INSERT INTO kpis ("kpiId", "timestamp", "max", "min", "avg", "StandardDeviation", "totalRawEntries", "linkId", "deviceId")
                                    VALUES (:kpiId, :timestamp, :max, :min, :avg, :StandardDeviation, :totalRawEntries, :linkId, :deviceId)
                                    ON CONFLICT DO NOTHING
                                """)
                                session.execute(insert_sql, record)
                                session.commit()
                                total_processed += 1
                            except Exception as fallback_e:
                                logger.warning(f"Failed to insert record: {record}, error: {str(fallback_e)}")
                                session.rollback()
                        else:
                            logger.warning(f"Failed to upsert record: {record}, error: {str(inner_e)}")
                            session.rollback()
    
    logger.info(f"Bulk upsert completed: {total_processed} records processed")
    return total_processed


async def fetch_all_kpis_concurrent(
    link_ids: List[int],
    max_concurrent: int = 5
) -> Dict[int, List[Dict[str, Any]]]:
    """
    Fetch KPIs for multiple link IDs concurrently with rate limiting.
    
    Args:
        link_ids: List of link IDs to fetch
        max_concurrent: Maximum concurrent requests
        
    Returns:
        Dictionary mapping link_id to KPI data
    """
    semaphore = asyncio.Semaphore(max_concurrent)
    results = {}
    
    async def fetch_with_semaphore(client: KPIsAPIClient, link_id: int):
        async with semaphore:
            try:
                data = await client.fetch_kpis_for_link(link_id)
                return link_id, data
            except APIException as e:
                logger.error(f"Failed to fetch KPIs for link_id={link_id}: {e}")
                return link_id, []
    
    async with KPIsAPIClient() as client:
        tasks = [fetch_with_semaphore(client, link_id) for link_id in link_ids]
        completed = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in completed:
            if isinstance(result, Exception):
                logger.error(f"Task failed with exception: {result}")
            else:
                link_id, data = result
                results[link_id] = data
    
    return results


def run_kpis_pipeline(
    batch_size: int = 1000,
    max_concurrent_requests: int = 5
) -> Dict[str, Any]:
    """
    Run the KPIs data pipeline with proper error handling and transaction management.
    
    Flow:
    1. Get list of unique link_ids from entities table
    2. For each link_id, fetch KPIs from API endpoint
    3. Store KPIs records in PostgreSQL kpis table
    
    Args:
        batch_size: Number of records to process per batch
        max_concurrent_requests: Maximum concurrent API requests
        
    Returns:
        Dictionary with pipeline execution statistics
        
    Raises:
        PipelineException: If pipeline execution fails
    """
    from app.core.exceptions import PipelineException
    
    logger.info("Starting KPIs data pipeline")
    
    stats = {
        'total_entities': 0,
        'total_links': 0,
        'processed_links': 0,
        'skipped_links': 0,
        'total_kpis_upserted': 0,
        'errors': [],
        'start_time': datetime.now().isoformat(),
        'end_time': None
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
    
    # Create indexes for optimization
    try:
        logger.info("Creating database indexes")
        create_kpis_indexes()
        logger.info("Database indexes created successfully")
    except Exception as e:
        logger.warning(f"Could not create all indexes: {str(e)}")
    
    # Test database connection
    if not db_manager.test_connection():
        raise DatabaseException(
            message="Database connection test failed"
        )
    
    # Step 1: Get unique link_ids from entities table
    try:
        with db_manager.get_session() as session:
            # Get all entities
            entities = session.query(Entities).all()
            stats['total_entities'] = len(entities)
            logger.info(f"Found {len(entities)} entities")
            
            if not entities:
                logger.error("No entities found in the database. The entities pipeline must be run first.")
                raise DatabaseException(
                    message="No entities found in database. Run entities pipeline first."
                )
            
            # Get unique link_ids with their associated device and kpi info
            link_info_map: Dict[int, Dict[str, Any]] = {}
            for entity in entities:
                if entity.linkId is None:
                    continue
                if entity.linkId not in link_info_map:
                    link_info_map[entity.linkId] = {
                        'deviceId': entity.deviceId,
                        'kpiId': entity.kpiId
                    }
            
            stats['total_links'] = len(link_info_map)
            logger.info(f"Found {len(link_info_map)} unique links to process")
        
        # Step 2: Fetch KPIs from API for each link_id
        link_ids = list(link_info_map.keys())
        
        # Run async fetch in event loop
        kpis_results = asyncio.run(
            fetch_all_kpis_concurrent(link_ids, max_concurrent_requests)
        )
        
        # Step 3: Process and prepare records
        all_kpis_records = []
        
        for link_id, kpis_data in kpis_results.items():
            if not kpis_data:
                logger.info(f"No KPIs data for link_id={link_id}")
                stats['skipped_links'] += 1
                continue
            
            link_info = link_info_map.get(link_id, {})
            
            # Prepare records for bulk insertion
            kpis_records = prepare_kpis_records(
                kpis_data,
                link_id,
                link_info.get('deviceId'),
                link_info.get('kpiId')
            )
            all_kpis_records.extend(kpis_records)
            stats['processed_links'] += 1
            logger.info(f"Prepared {len(kpis_records)} KPIs records for link_id={link_id}")
        
        # Step 4: Bulk upsert all KPIs records
        if all_kpis_records:
            logger.info(f"Starting bulk upsert of {len(all_kpis_records)} KPIs records")
            upserted_count = bulk_upsert_kpis(all_kpis_records, batch_size=batch_size)
            stats['total_kpis_upserted'] = upserted_count
            logger.info(f"Bulk upsert completed: {upserted_count} records")
        else:
            logger.info("No KPIs records to process")
        
        stats['end_time'] = datetime.now().isoformat()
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
    import argparse
    
    parser = argparse.ArgumentParser(description='KPIs Pipeline')
    parser.add_argument('--batch-size', type=int, default=1000, help='Batch size for bulk operations')
    parser.add_argument('--max-concurrent', type=int, default=5, help='Maximum concurrent API requests')
    args = parser.parse_args()
    
    logger.info("Starting KPIs pipeline execution")
    try:
        result = run_kpis_pipeline(
            batch_size=args.batch_size,
            max_concurrent_requests=args.max_concurrent
        )
        logger.info(f"KPIs pipeline execution completed successfully: {result}")
    except Exception as e:
        logger.error(f"KPIs pipeline execution failed: {str(e)}")
        raise
