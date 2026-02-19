"""
KPIs Pipeline Module with Prefect Integration

This module handles the extraction of KPI data from the KPIs API endpoint
and insertion into PostgreSQL (kpis table) using Prefect for orchestration.

Flow:
1. Get list of unique link_ids from entities table
2. For each link_id, fetch KPIs from API endpoint
3. Store KPIs records in PostgreSQL kpis table

Features:
- Prefect task-based architecture with async support
- Rate limiting with token bucket algorithm
- Exponential backoff retry logic
- Connection pooling for HTTP requests
- Deduplication using upsert logic
- Database indexes for query optimization
- Batch processing for large data volumes
- Built-in monitoring and observability
"""

import httpx
import asyncio
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from contextlib import asynccontextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from loguru import logger
from prefect import task, flow, get_run_logger
from prefect.tasks import task_input_hash
from prefect.concurrency.sync import concurrency

from app.core.config import settings
from app.models.models import Entities, KPIs, Base
from app.core.database import DatabaseManager
from app.core.exceptions import APIException, DatabaseException, ErrorCode, PipelineException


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

# Initialize database manager (using singleton pattern)
db_manager = DatabaseManager.get_instance(
    "kpis_target",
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


# ============== Prefect Tasks ==============

@task(
    name="test-database-connection",
    description="Test connectivity to target database",
    retries=3,
    retry_delay_seconds=5,
    tags=["database", "connectivity"]
)
def test_database_connection() -> bool:
    """
    Test database connection to target database.
    
    Returns:
        True if connection successful
        
    Raises:
        DatabaseException: If connection fails
    """
    logger.info("Testing database connection")
    
    if not db_manager.test_connection():
        raise DatabaseException(
            message="Database connection test failed"
        )
    
    logger.info("Database connection successful")
    return True


@task(
    name="create-kpis-tables",
    description="Create KPIs table and indexes in target database",
    retries=2,
    retry_delay_seconds=10,
    tags=["database", "ddl"]
)
def create_kpis_tables() -> bool:
    """
    Create the KPIs table and indexes in the target database.
    
    Returns:
        True if table creation successful
        
    Raises:
        DatabaseException: If table creation fails
    """
    logger.info("Creating KPIs table in target database")
    
    try:
        Base.metadata.create_all(engine)
        logger.info("KPIs table created or already exists")
    except Exception as e:
        logger.error(f"Error creating tables: {str(e)}")
        raise DatabaseException(
            message="Failed to create database tables",
            original_exception=e
        )
    
    # Create indexes
    indexes = [
        "CREATE UNIQUE INDEX IF NOT EXISTS kpis_unique_idx ON kpis (\"kpiId\", \"timestamp\", \"deviceId\")",
        "CREATE INDEX IF NOT EXISTS idx_kpis_link_id ON kpis (\"linkId\")",
        "CREATE INDEX IF NOT EXISTS idx_kpis_timestamp ON kpis (\"timestamp\")",
        "CREATE INDEX IF NOT EXISTS idx_kpis_device_id ON kpis (\"deviceId\")",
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
    
    logger.info("Database indexes created/verified")
    return True


@task(
    name="get-link-ids",
    description="Extract unique link IDs from entities table",
    tags=["database", "extraction"]
)
def get_link_ids() -> Dict[int, Dict[str, Any]]:
    """
    Get unique link_ids from entities table with their associated info.
    
    Returns:
        Dictionary mapping link_id to device and kpi info
        
    Raises:
        DatabaseException: If query fails or no entities found
    """
    logger.info("Fetching link IDs from entities table")
    
    with db_manager.get_session() as session:
        entities = session.query(Entities).all()
        logger.info(f"Found {len(entities)} entities")
        
        if not entities:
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
        
        logger.info(f"Found {len(link_info_map)} unique links to process")
        return link_info_map


@task(
    name="fetch-kpis-for-link",
    description="Fetch KPI data for a single link ID from API",
    retries=3,
    retry_delay_seconds=lambda retry_count: 2 ** retry_count,
    tags=["api", "extraction"],
    cache_key_fn=task_input_hash,
    cache_expiration=timedelta(hours=1)
)
async def fetch_kpis_for_link_task(
    link_id: int,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Fetch KPI data for a single link ID with Prefect retry handling.
    
    Args:
        link_id: Link ID to fetch KPIs for
        start_date: Start date for KPI data
        end_date: End date for KPI data
        
    Returns:
        List of KPI data records
    """
    async with KPIsAPIClient() as client:
        data = await client.fetch_kpis_for_link(link_id, start_date, end_date)
        return data


@task(
    name="fetch-all-kpis",
    description="Fetch KPIs for all link IDs concurrently",
    tags=["api", "extraction", "concurrent"]
)
async def fetch_all_kpis_task(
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
    
    async def fetch_with_semaphore(link_id: int):
        async with semaphore:
            try:
                async with KPIsAPIClient() as client:
                    data = await client.fetch_kpis_for_link(link_id)
                    return link_id, data
            except APIException as e:
                logger.error(f"Failed to fetch KPIs for link_id={link_id}: {e}")
                return link_id, []
    
    tasks = [fetch_with_semaphore(link_id) for link_id in link_ids]
    completed = await asyncio.gather(*tasks, return_exceptions=True)
    
    for result in completed:
        if isinstance(result, Exception):
            logger.error(f"Task failed with exception: {result}")
        else:
            link_id, data = result
            results[link_id] = data
    
    return results


@task(
    name="transform-kpis-data",
    description="Transform raw KPI data into insertable records",
    tags=["transformation"]
)
def transform_kpis_data(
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
        device_id: Device ID (optional)
        kpi_id: KPI ID (optional)
        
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
    
    logger.info(f"Transformed {len(records)} KPI records for link_id={link_id}")
    return records


@task(
    name="bulk-upsert-kpis",
    description="Bulk upsert KPI records into database",
    retries=3,
    retry_delay_seconds=5,
    tags=["database", "loading"]
)
def bulk_upsert_kpis_task(
    records: List[Dict[str, Any]], 
    batch_size: Optional[int] = None
) -> int:
    """
    Perform bulk upsert (insert or update) operation with batching.
    
    Args:
        records: List of KPI records to upsert
        batch_size: Number of records to process per batch (defaults to settings.batch_size)
        
    Returns:
        Number of records processed
    """
    if not records:
        logger.warning("No records provided for upsert")
        return 0
    
    # Use configured batch size if not provided
    batch_size = batch_size or settings.batch_size
    
    total_processed = 0
    
    for i in range(0, len(records), batch_size):
        batch = records[i:i + batch_size]
        batch_success = False
        
        # Use a fresh session for each batch to avoid InFailedSqlTransaction errors
        with db_manager.get_session() as session:
            try:
                # Use raw SQL for upsert to handle VARCHAR columns properly
                for record in batch:
                    upsert_sql = text("""
                        INSERT INTO kpis ("kpiId", "timestamp", "max", "min", "avg", "StandardDeviation", "totalRawEntries", "linkId", "deviceId")
                        VALUES (:kpiId, :timestamp, :max, :min, :avg, :StandardDeviation, :totalRawEntries, :linkId, :deviceId)
                        ON CONFLICT ("kpiId", "timestamp", "deviceId")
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
                batch_success = True
                logger.debug(f"Upserted batch {i//batch_size + 1}: {len(batch)} records")
                
            except Exception as e:
                logger.warning(f"Batch upsert failed, trying individual records: {str(e)}")
                # Session will be closed and rolled back by context manager
                # Process each record individually with its own session below
        
        # Process failed batch records individually with fresh sessions
        if not batch_success:
            for record in batch:
                # Each record gets its own session to avoid transaction state issues
                with db_manager.get_session() as individual_session:
                    try:
                        upsert_sql = text("""
                            INSERT INTO kpis ("kpiId", "timestamp", "max", "min", "avg", "StandardDeviation", "totalRawEntries", "linkId", "deviceId")
                            VALUES (:kpiId, :timestamp, :max, :min, :avg, :StandardDeviation, :totalRawEntries, :linkId, :deviceId)
                            ON CONFLICT ("kpiId", "timestamp", "deviceId")
                            DO UPDATE SET
                                "max" = EXCLUDED."max",
                                "min" = EXCLUDED."min",
                                "avg" = EXCLUDED."avg",
                                "StandardDeviation" = EXCLUDED."StandardDeviation",
                                "totalRawEntries" = EXCLUDED."totalRawEntries",
                                "linkId" = EXCLUDED."linkId"
                        """)
                        individual_session.execute(upsert_sql, record)
                        individual_session.commit()
                        total_processed += 1
                    except Exception as inner_e:
                        error_str = str(inner_e).lower()
                        if "constraint" in error_str or "idx_kpis_unique" in error_str or "unique" in error_str or "duplicate" in error_str:
                            try:
                                # Rollback the failed transaction before attempting fallback
                                individual_session.rollback()
                                insert_sql = text("""
                                    INSERT INTO kpis ("kpiId", "timestamp", "max", "min", "avg", "StandardDeviation", "totalRawEntries", "linkId", "deviceId")
                                    VALUES (:kpiId, :timestamp, :max, :min, :avg, :StandardDeviation, :totalRawEntries, :linkId, :deviceId)
                                    ON CONFLICT DO NOTHING
                                """)
                                individual_session.execute(insert_sql, record)
                                individual_session.commit()
                                total_processed += 1
                            except Exception as fallback_e:
                                logger.warning(f"Failed to insert record: {record}, error: {str(fallback_e)}")
                        else:
                            logger.warning(f"Failed to upsert record: {record}, error: {str(inner_e)}")
    
    logger.info(f"Bulk upsert completed: {total_processed} records processed")
    return total_processed


# ============== Prefect Flow ==============

@flow(
    name="kpis-pipeline",
    description="ETL pipeline for extracting and loading KPI data from API",
    retries=1,
    retry_delay_seconds=60,
    log_prints=True,
    timeout_seconds=7200  # 2 hour timeout
)
def run_kpis_pipeline(
    batch_size: Optional[int] = None,
    max_concurrent_requests: int = 5,
    skip_table_creation: bool = False
) -> Dict[str, Any]:
    """
    Run the KPIs data pipeline with Prefect orchestration.
    
    Flow:
    1. Test database connection
    2. Create tables and indexes (optional)
    3. Get link IDs from entities table
    4. Fetch KPIs from API for each link
    5. Transform and prepare records
    6. Bulk upsert into database
    
    Args:
        batch_size: Number of records to process per batch (defaults to settings.batch_size)
        max_concurrent_requests: Maximum concurrent API requests
        skip_table_creation: Skip table creation if already exists
        
    Returns:
        Dictionary with pipeline execution statistics
        
    Raises:
        PipelineException: If pipeline execution fails
    """
    # Use configured batch size if not provided
    batch_size = batch_size or settings.batch_size
    
    logger.info(f"Starting KPIs data pipeline with Prefect (batch_size={batch_size})")
    
    stats = {
        'total_entities': 0,
        'total_links': 0,
        'processed_links': 0,
        'skipped_links': 0,
        'total_kpis_upserted': 0,
        'errors': [],
        'start_time': datetime.now().isoformat(),
        'end_time': None,
        'status': 'started'
    }
    
    try:
        # Step 1: Test database connection
        test_database_connection()
        
        # Step 2: Create tables and indexes
        if not skip_table_creation:
            create_kpis_tables()
        
        # Step 3: Get link IDs from entities
        link_info_map = get_link_ids()
        stats['total_links'] = len(link_info_map)
        
        link_ids = list(link_info_map.keys())
        
        # Step 4: Fetch KPIs from API (async)
        kpis_results = asyncio.run(
            fetch_all_kpis_task(link_ids, max_concurrent_requests)
        )
        
        # Step 5: Transform and prepare records
        all_kpis_records = []
        
        for link_id, kpis_data in kpis_results.items():
            if not kpis_data:
                logger.info(f"No KPIs data for link_id={link_id}")
                stats['skipped_links'] += 1
                continue
            
            link_info = link_info_map.get(link_id, {})
            
            # Transform records
            kpis_records = transform_kpis_data(
                kpis_data=kpis_data,
                link_id=link_id,
                device_id=link_info.get('deviceId'),
                kpi_id=link_info.get('kpiId')
            )
            all_kpis_records.extend(kpis_records)
            stats['processed_links'] += 1
            logger.info(f"Prepared {len(kpis_records)} KPIs records for link_id={link_id}")
        
        # Step 6: Bulk upsert all KPIs records
        if all_kpis_records:
            logger.info(f"Starting bulk upsert of {len(all_kpis_records)} KPIs records")
            upserted_count = bulk_upsert_kpis_task(all_kpis_records, batch_size=batch_size)
            stats['total_kpis_upserted'] = upserted_count
            logger.info(f"Bulk upsert completed: {upserted_count} records")
        else:
            logger.info("No KPIs records to process")
        
        stats['end_time'] = datetime.now().isoformat()
        stats['status'] = 'completed'
        
        logger.info("KPIs data pipeline completed successfully")
        logger.info(f"Pipeline statistics: {stats}")
        
        return stats
        
    except DatabaseException as e:
        error_msg = f"Database error in KPIs pipeline: {str(e)}"
        logger.error(error_msg)
        stats['errors'].append(error_msg)
        stats['status'] = 'failed'
        stats['end_time'] = datetime.now().isoformat()
        
        raise PipelineException(
            message="KPIs pipeline failed due to database error",
            original_exception=e
        )
        
    except APIException as e:
        error_msg = f"API error in KPIs pipeline: {str(e)}"
        logger.error(error_msg)
        stats['errors'].append(error_msg)
        stats['status'] = 'failed'
        stats['end_time'] = datetime.now().isoformat()
        
        raise PipelineException(
            message="KPIs pipeline failed due to API error",
            original_exception=e
        )
        
    except Exception as e:
        error_msg = f"Unexpected error in KPIs pipeline: {str(e)}"
        logger.error(error_msg)
        stats['errors'].append(error_msg)
        stats['status'] = 'failed'
        stats['end_time'] = datetime.now().isoformat()
        
        raise PipelineException(
            message="KPIs pipeline failed unexpectedly",
            original_exception=e
        )


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='KPIs Pipeline with Prefect')
    parser.add_argument(
        '--batch-size', 
        type=int, 
        default=None, 
        help=f'Batch size for bulk operations (default: {settings.batch_size})'
    )
    parser.add_argument(
        '--max-concurrent', 
        type=int, 
        default=5, 
        help='Maximum concurrent API requests'
    )
    parser.add_argument(
        '--skip-table-creation',
        action='store_true',
        help='Skip table creation step'
    )
    args = parser.parse_args()
    
    logger.info("Starting KPIs pipeline execution with Prefect")
    
    try:
        result = run_kpis_pipeline(
            batch_size=args.batch_size,
            max_concurrent_requests=args.max_concurrent,
            skip_table_creation=args.skip_table_creation
        )
        logger.info(f"KPIs pipeline execution completed successfully: {result}")
    except Exception as e:
        logger.error(f"KPIs pipeline execution failed: {str(e)}")
        raise
