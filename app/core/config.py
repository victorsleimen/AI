from pydantic_settings import BaseSettings
from dotenv import load_dotenv
from loguru import logger
from typing import Optional
#from functools import lru_cache

logger.add("logs/config.log", rotation="10 MB", level="INFO")

load_dotenv()

class Settings(BaseSettings):
    # Database configurations
    source_database_url: str
    target_database_url: str
    
    # JWT configuration
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    
    # Application settings
    app_name: str = "bcai"
    debug: bool = False
    host: str = "localhost"
    port: int = 8011
    
    # KPIs API configuration
    kpis_api_url: str = "https://inpulse.bcomintelsat.com/api/kpidata/filtered"
    kpis_collection_name: str = "1hour"
    api_timeout: int = 30
    api_max_retries: int = 3
    api_max_calls_per_minute: int = 8
    api_retry_delay: float = 1.0  # Base delay between retries (exponential backoff)
    api_retry_multiplier: float = 2.0  # Multiplier for exponential backoff
    
    # API Authentication
    api_token: Optional[str] = None  # Bearer token for API authentication
    
    # SSL/TLS configuration
    ssl_verify: bool = True
    ssl_cert_path: Optional[str] = None
    ssl_key_path: Optional[str] = None
    ssl_ca_bundle_path: Optional[str] = None
    
    # Rate limiting configuration
    rate_limit_enabled: bool = True
    rate_limit_per_second: float = 0.5  # Max requests per second (8 per minute = ~0.133 per second)
    rate_limit_burst: int = 3  # Allow burst of up to 3 requests
    
    # MongoDB configuration (kept for backward compatibility, but not used in API mode)
    mongo_host: Optional[str] = None
    mongo_port: int = 8217
    mongo_db_name: Optional[str] = None
    mongo_username: Optional[str] = None
    mongo_password: Optional[str] = None
    mongo_auth_db: str = "admin"
    mongo_auth_mechanism: str = "SCRAM-SHA-1"

    # Database pool configuration
    db_pool_size: int = 10  # Increased from 5 for better concurrency
    db_max_overflow: int = 20  # Increased from 10 for peak loads
    db_pool_timeout: int = 30
    db_pool_recycle: int = 3600
    db_pool_pre_ping: bool = True
    
    # Batch processing configuration
    batch_size: Optional[int] = None # Number of records to process per batch in ETL pipelines
    
    # Date range for KPIs data
    start_date: str
    end_date: str
    
    # Monitoring configuration
    enable_metrics: bool = True
    metrics_port: int = 9090
    enable_alerting: bool = True
    alert_webhook_url: Optional[str] = None
    
    # Prefect configuration
    prefect_api_url: Optional[str] = None  # Prefect Cloud API URL or local server
    prefect_work_pool_name: str = "default-agent-pool"
    prefect_work_queue_name: str = "default"
    prefect_task_retry_count: int = 3
    prefect_task_retry_delay_seconds: int = 5
    prefect_flow_timeout_seconds: int = 7200  # 2 hours default
    prefect_task_timeout_seconds: int = 600   # 10 minutes default
    prefect_cache_expiration_hours: int = 1
    prefect_log_level: str = "INFO"
    
    # Email configuration
    email_host: Optional[str] = None
    email_port: Optional[int] = None
    email_username: Optional[str] = None
    email_password: Optional[str] = None
    email_from: Optional[str] = None
    
    # Security configuration
    cors_origins: list[str] = ["*"]  # Configure appropriately for production
    trusted_hosts: list[str] = ["*"]  # Configure appropriately for production
    
    # Analytical thresholds
    grade_warning_threshold: float = 7.0
    grade_critical_threshold: float = 6.0
    ib_degradation_threshold: float = 0.2
    ob_degradation_threshold: float = 0.2
    instability_threshold: float = 0.3
    availability_threshold: float = 0.95
    performance_threshold: float = 0.8
    congestion_threshold: float = 0.5
    latency_threshold: float = 600.0  # ms
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        logger.info("Configuration loaded successfully")
        
        # Validate critical settings
        self._validate_settings()
    
    def _validate_settings(self) -> None:
        """Validate critical configuration settings."""
        # Check for hardcoded credentials in URLs
        if "@" in self.source_database_url and ":" in self.source_database_url.split("@")[0]:
            logger.warning("Credentials detected in source_database_url - consider using environment variables")
        
        if "@" in self.target_database_url and ":" in self.target_database_url.split("@")[0]:
            logger.warning("Credentials detected in target_database_url - consider using environment variables")
        
        # Validate date format
        try:
            from datetime import datetime
            datetime.fromisoformat(self.start_date.replace('Z', '+00:00'))
            datetime.fromisoformat(self.end_date.replace('Z', '+00:00'))
        except ValueError as e:
            logger.error(f"Invalid date format: {str(e)}")
            raise

    class Config:
        env_file = ".env"

try:
    settings = Settings()
    logger.info("Settings instance created successfully")
except Exception as e:
    logger.error(f"Failed to create settings instance: {str(e)}")
    raise e

"""Get cached settings instance"""
"""
@lru_cache()
def get_settings() -> Settings:
    return Settings()"""
