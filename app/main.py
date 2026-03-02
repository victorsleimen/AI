from fastapi import FastAPI, Request, Response, HTTPException, status, BackgroundTasks
from typing import Any, Callable, Dict, List, Optional
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from contextlib import asynccontextmanager
from app.api.schemas import (
    PipelineRequest,
    KPIsPipelineRequest,
    PipelineResponse,
    TaskResponse,
    HealthCheckResponse,
    AlertResponse,
    MetricsResponse
)
from app.core.config import settings
from loguru import logger
from app.core.security import SecurityHeaders
from app.core.monitoring import (
    metrics_collector,
    health_checker,
    alert_manager,
    get_system_status,
    track_metric
)
from app.core.exceptions import BCAIException, handle_exception
from app.core.database import DatabaseManager
from app.services.scheduler import start_scheduler, shutdown_scheduler
from app.core.tasks import task_manager, TaskStatus
from app.api.v1.anomaly import routes as anomaly_routes
import time
import os

# Configure logger
logger.add("logs/app.log", rotation="10 MB", level="INFO")

# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)

# Initialize database manager for health checks
db_manager = DatabaseManager(
    database_url=settings.target_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping
)

# Register health check for database
health_checker.register_check("database", db_manager.test_connection)

# Register ML models health check
def check_ml_models_health() -> bool:
    """Check if ML models are available."""
    try:
        from app.services.model_management import ModelManager
        manager = ModelManager()
        models = manager.list_models()
        return len(models) > 0
    except Exception:
        return False

health_checker.register_check("ml_models", check_ml_models_health)

# Setup alert webhook if configured
if settings.alert_webhook_url:
    alert_manager.set_webhook_url(settings.alert_webhook_url)

# Setup default alerts
from app.core.monitoring import setup_default_alerts
setup_default_alerts(db_manager)


# ============================================================================
# Lifespan Event Handler
# ============================================================================

def clear_log_files():
    """Rotate or clear log files based on environment."""
    import pathlib
    
    # Create logs directory if it doesn't exist
    log_dir = pathlib.Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    # In production, we should let loguru rotate rather than truncating
    if settings.debug:
        log_files = ["logs/app.log", "logs/config.log"]
        for log_file in log_files:
            try:
                if os.path.exists(log_file):
                    with open(log_file, 'w') as f:
                        f.truncate(0)
                    logger.info(f"Cleared log file: {log_file} (Debug mode)")
            except Exception as e:
                logger.warning(f"Failed to clear log file {log_file}: {str(e)}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown events."""
    # Startup
    logger.info(f"Starting {settings.app_name} application")
    
    # Clear log files on startup
    clear_log_files()
    
    # Test database connection
    if db_manager.test_connection():
        logger.info("Database connection successful")
    else:
        logger.error("Database connection failed")
        alert_manager.create_alert(
            severity="critical",
            title="Database Connection Failed",
            message="Failed to connect to database on startup"
        )
    
    # Start the background scheduler for midnight pipeline runs
    start_scheduler()
    
    logger.info(f"{settings.app_name} application started successfully")
    
    yield
    
    # Shutdown
    logger.info(f"Shutting down {settings.app_name} application")
    
    # Shutdown the background scheduler
    shutdown_scheduler()
    
    # Close database connections
    DatabaseManager.close_all()
    
    logger.info(f"{settings.app_name} application shutdown complete")


# Initialize FastAPI app with lifespan
app = FastAPI(
    title=f"{settings.app_name.upper()} AI API",
    description="""
    BCom AI Platform Services for Network Monitoring and Anomaly Detection.
    
    ## Features
    * **Anomaly Detection**: Detect RF and Traffic degradation.
    * **Correlation Analysis**: Identify root causes for network issues.
    * **Recommendation Engine**: Actionable insights for network optimization.
    * **Async Pipelines**: Background data processing for large datasets.
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
    contact={
        "name": "BCOM DEV",
        "url": "https://bcomsat.com",
        "email": "dev@bcomsat.com",
    },
    license_info={
        "name": "Proprietary",
    }
)

# Add rate limit exception handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ============================================================================
# Middleware Configuration
# ============================================================================

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# GZip Middleware for response compression
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Trusted Host Middleware (prevents Host header attacks)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.trusted_hosts
)

# Register API routers
app.include_router(anomaly_routes.router, prefix="/api/v1")


# ============================================================================
# Security Headers Middleware
# ============================================================================

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    
    # Get security headers
    security_headers = SecurityHeaders.get_headers()
    
    # Add headers to response
    for header_name, header_value in security_headers.items():
        response.headers[header_name] = header_value
    
    # Add X-Request-ID for tracing
    response.headers["X-Request-ID"] = getattr(request.state, "request_id", "unknown")
    
    return response


# ============================================================================
# Request ID Middleware
# ============================================================================

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Add unique request ID for tracing."""
    import uuid
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    
    # Log request
    start_time = time.time()
    logger.info(f"Request started: {request.method} {request.url.path} [ID: {request_id}]")
    
    # Process request
    response = await call_next(request)
    
    # Calculate duration
    duration = time.time() - start_time
    
    # Log response
    logger.info(
        f"Request completed: {request.method} {request.url.path} "
        f"[ID: {request_id}] Status: {response.status_code} Duration: {duration:.3f}s"
    )
    
    # Track metrics
    metrics_collector.increment("http_requests_total")
    metrics_collector.record_timing("http_request_duration", duration)
    
    if response.status_code >= 400:
        metrics_collector.increment(f"http_errors_{response.status_code}")
    
    return response


# ============================================================================
# Exception Handlers
# ============================================================================

@app.exception_handler(BCAIException)
async def bcai_exception_handler(request: Request, exc: BCAIException):
    """Handle BCAI custom exceptions."""
    logger.error(f"BCAIException: {exc.code.value} - {exc.message}")
    
    metrics_collector.increment(f"bcai_exception_{exc.code.value}")
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=exc.to_dict()
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle request validation errors."""
    logger.error(f"Validation error: {exc.errors()}")
    
    metrics_collector.increment("validation_errors")
    
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "VAL_6000",
                "message": "Request validation failed",
                "details": {"errors": exc.errors()}
            }
        }
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Handle HTTP exceptions."""
    logger.error(f"HTTP exception: {exc.status_code} - {exc.detail}")
    
    metrics_collector.increment(f"http_exception_{exc.status_code}")
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": exc.detail
            }
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle all other exceptions."""
    logger.exception(f"Unhandled exception: {str(exc)}")
    
    metrics_collector.increment("unhandled_exceptions")
    
    # Create alert for unhandled exceptions
    alert_manager.create_alert(
        severity="error",
        title="Unhandled Exception",
        message=f"Unhandled exception in {request.method} {request.url.path}: {str(exc)}",
        labels={"path": request.url.path, "method": request.method}
    )
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "GEN_9000",
                "message": "An internal server error occurred"
            }
        }
    )


# ============================================================================
# API Endpoints
# ============================================================================

@app.get("/", tags=["System"], summary="API Root", include_in_schema=True)
@limiter.limit("100/minute")
async def root(request: Request):
    """Root endpoint."""
    logger.info("Root endpoint accessed")
    return {
        "message": f"Welcome to {settings.app_name} API",
        "version": "1.0.0",
        "status": "operational"
    }


@app.get(
    "/health", 
    response_model=HealthCheckResponse,
    tags=["Monitoring"],
    summary="General Health Check",
    description="Check the combined health of all system components including database and external APIs."
)
@limiter.limit("200/minute")
async def health_check(request: Request):
    """Health check endpoint."""
    logger.info("Health check endpoint accessed")
    
    health_status = health_checker.run_all_checks()
    
    # Return appropriate status code
    status_code = status.HTTP_200_OK if health_status["status"] == "healthy" else status.HTTP_503_SERVICE_UNAVAILABLE
    
    return JSONResponse(
        status_code=status_code,
        content=health_status
    )


@app.get(
    "/health/db",
    tags=["Monitoring"],
    summary="Database Health Check",
    description="Verify the connectivity and responsiveness of the target database."
)
@limiter.limit("200/minute")
async def database_health(request: Request):
    """Database health check endpoint."""
    result = health_checker.run_check("database")
    return result


@app.get(
    "/metrics", 
    response_model=MetricsResponse,
    tags=["Monitoring"],
    summary="System Metrics",
    description="Retrieve real-time performance metrics and event counters."
)
@limiter.limit("100/minute")
async def metrics(request: Request):
    """Metrics endpoint for monitoring."""
    return MetricsResponse(
        metrics=metrics_collector.get_all_metrics()
    )


@app.get(
    "/alerts", 
    response_model=AlertResponse,
    tags=["Monitoring"],
    summary="System Alerts",
    description="Fetch a list of active or resolved system alerts with optional severity filtering."
)
@limiter.limit("100/minute")
async def alerts(request: Request, severity: str = None, limit: int = 100):
    """Get alerts with optional filtering."""
    from datetime import datetime
    alerts_list = alert_manager.get_alerts(severity=severity, limit=limit)
    
    return AlertResponse(
        alerts=[
            {
                "severity": a.severity,
                "title": a.title,
                "message": a.message,
                "timestamp": a.timestamp,
                "labels": a.labels,
                "resolved": a.resolved
            }
            for a in alerts_list
        ],
        count=len(alerts_list),
        timestamp=datetime.now()
    )


@app.get(
    "/status",
    tags=["Monitoring"],
    summary="Complete System Status",
    description="Get a comprehensive overview of system version, health, and recent activities."
)
@limiter.limit("100/minute")
async def system_status(request: Request):
    """Get overall system status."""
    return get_system_status()


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Favicon endpoint."""
    logger.info("Favicon endpoint accessed")
    return FileResponse("favicon.ico")


# ============================================================================
# Task Tracking Endpoints
# ============================================================================

@app.get(
    "/api/v1/tasks/{task_id}", 
    response_model=TaskResponse,
    tags=["Task Management"],
    summary="Get Task Status",
    description="Retrieve the current state, progress, and results of a registered background task."
)
@limiter.limit("100/minute")
async def get_task_status(request: Request, task_id: str):
    """Get the status of a background task."""
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found"
        )
    return task.to_dict()


# ============================================================================
# Pipeline Trigger Endpoints
# ============================================================================

async def run_pipeline_task(task_id: str, pipeline_func: Any, **kwargs):
    """Wrapper function to run pipeline as a background task."""
    task_manager.update_task(task_id, TaskStatus.RUNNING)
    try:
        result = pipeline_func(**kwargs)
        task_manager.update_task(task_id, TaskStatus.SUCCESS, result=result)
    except Exception as e:
        logger.error(f"Background task failed: {str(e)}")
        task_manager.update_task(task_id, TaskStatus.FAILED, error=str(e))
        
        # Also create a system alert
        alert_manager.create_alert(
            severity="error",
            title=f"Pipeline Task Failed",
            message=f"Background pipeline execution failed: {str(e)}"
        )

@app.post(
    "/pipeline/entities/run", 
    response_model=PipelineResponse,
    tags=["Pipelines"],
    summary="Run Entities Pipeline",
    description="Trigger the entities data ingestion and synchronization pipeline as a background task."
)
@limiter.limit("10/minute")
async def run_entities_pipeline_endpoint(
    request: Request, 
    body: PipelineRequest, 
    background_tasks: BackgroundTasks
):
    """Trigger the entities pipeline as a background task."""
    from app.pipelines.entities_pipeline import run_entities_pipeline
    
    logger.info("Entities pipeline triggered via API (Async)")
    
    task_id = task_manager.create_task("Entities Pipeline")
    
    background_tasks.add_task(
        run_pipeline_task,
        task_id=task_id,
        pipeline_func=run_entities_pipeline,
        batch_size=body.batch_size,
        skip_table_creation=body.skip_table_creation
    )
    
    metrics_collector.increment("pipeline_entities_triggered")
    
    return {
        "status": "accepted",
        "message": "Entities pipeline started in background",
        "task_id": task_id
    }


@app.post(
    "/pipeline/kpis/run", 
    response_model=PipelineResponse,
    tags=["Pipelines"],
    summary="Run KPIs Pipeline",
    description="Trigger the KPI collection and processing pipeline as a background task. This involves fetching data from external APIs."
)
@limiter.limit("10/minute")
async def run_kpis_pipeline_endpoint(
    request: Request, 
    body: KPIsPipelineRequest, 
    background_tasks: BackgroundTasks
):
    """Trigger the KPIs pipeline as a background task."""
    from app.pipelines.kpis_pipeline import run_kpis_pipeline
    
    logger.info("KPIs pipeline triggered via API (Async)")
    
    task_id = task_manager.create_task("KPIs Pipeline")
    
    background_tasks.add_task(
        run_pipeline_task,
        task_id=task_id,
        pipeline_func=run_kpis_pipeline,
        batch_size=body.batch_size,
        max_concurrent_requests=body.max_concurrent_requests,
        skip_table_creation=body.skip_table_creation
    )
    
    metrics_collector.increment("pipeline_kpis_triggered")
    
    return {
        "status": "accepted",
        "message": "KPIs pipeline started in background",
        "task_id": task_id
    }


@app.post(
    "/pipeline/site_grades/run", 
    response_model=PipelineResponse,
    tags=["Pipelines"],
    summary="Run Site Grades Pipeline",
    description="Trigger the analytical pipeline that calculates site-level performance grades based on historical KPIs."
)
@limiter.limit("10/minute")
async def run_site_grades_pipeline_endpoint(
    request: Request, 
    body: PipelineRequest, 
    background_tasks: BackgroundTasks
):
    """Trigger the site grades pipeline as a background task."""
    from app.pipelines.site_grades_pipeline import run_site_grades_pipeline
    
    logger.info("Site grades pipeline triggered via API (Async)")
    
    task_id = task_manager.create_task("Site Grades Pipeline")
    
    background_tasks.add_task(
        run_pipeline_task,
        task_id=task_id,
        pipeline_func=run_site_grades_pipeline,
        batch_size=body.batch_size,
        skip_table_creation=body.skip_table_creation
    )
    
    metrics_collector.increment("pipeline_site_grades_triggered")
    
    return {
        "status": "accepted",
        "message": "Site grades pipeline started in background",
        "task_id": task_id
    }


if __name__ == "__main__":
    import uvicorn
    logger.info(f"Starting server on {settings.host}:{settings.port}")
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        access_log=True
    )
