from fastapi import FastAPI, Request, Response, HTTPException, status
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
    """Clear log files on startup."""
    import pathlib
    
    # Create logs directory if it doesn't exist
    log_dir = pathlib.Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    log_files = ["logs/app.log", "logs/config.log"]
    for log_file in log_files:
        try:
            if os.path.exists(log_file):
                with open(log_file, 'w') as f:
                    f.truncate(0)
                logger.info(f"Cleared log file: {log_file}")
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
    title=settings.app_name,
    debug=settings.debug,
    version="1.0.0",
    description="BCom AI Services",
    lifespan=lifespan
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

@app.get("/")
@limiter.limit("100/minute")
async def root(request: Request):
    """Root endpoint."""
    logger.info("Root endpoint accessed")
    return {
        "message": f"Welcome to {settings.app_name} API",
        "version": "1.0.0",
        "status": "operational"
    }


@app.get("/health")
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


@app.get("/health/db")
@limiter.limit("200/minute")
async def database_health(request: Request):
    """Database health check endpoint."""
    result = health_checker.run_check("database")
    return result


@app.get("/metrics")
@limiter.limit("100/minute")
async def metrics(request: Request):
    """Metrics endpoint for monitoring."""
    return metrics_collector.get_all_metrics()


@app.get("/alerts")
@limiter.limit("100/minute")
async def alerts(request: Request, severity: str = None, limit: int = 100):
    """Get alerts with optional filtering."""
    alerts_list = alert_manager.get_alerts(severity=severity, limit=limit)
    
    return {
        "alerts": [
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
        "count": len(alerts_list)
    }


@app.get("/status")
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
# Pipeline Trigger Endpoints
# ============================================================================

@app.post("/pipeline/entities/run", response_model=PipelineResponse)
@limiter.limit("10/minute")
async def run_entities_pipeline(request: Request, body: PipelineRequest):
    """Trigger the entities pipeline."""
    from app.pipelines.entities_pipeline import run_entities_pipeline
    
    logger.info("Entities pipeline triggered via API")
    
    try:
        result = run_entities_pipeline(
            batch_size=body.batch_size,
            skip_table_creation=body.skip_table_creation
        )
        metrics_collector.increment("pipeline_entities_success")
        
        return {
            "status": "success",
            "message": "Entities pipeline completed successfully",
            "result": result
        }
    except Exception as e:
        metrics_collector.increment("pipeline_entities_error")
        logger.error(f"Entities pipeline failed: {str(e)}")
        
        alert_manager.create_alert(
            severity="error",
            title="Entities Pipeline Failed",
            message=f"Entities pipeline execution failed: {str(e)}"
        )
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline execution failed: {str(e)}"
        )


@app.post("/pipeline/kpis/run", response_model=PipelineResponse)
@limiter.limit("10/minute")
async def run_kpis_pipeline(request: Request, body: KPIsPipelineRequest):
    """Trigger the KPIs pipeline."""
    from app.pipelines.kpis_pipeline import run_kpis_pipeline
    
    logger.info("KPIs pipeline triggered via API")
    
    try:
        result = run_kpis_pipeline(
            batch_size=body.batch_size,
            max_concurrent_requests=body.max_concurrent_requests,
            skip_table_creation=body.skip_table_creation
        )
        metrics_collector.increment("pipeline_kpis_success")
        
        return {
            "status": "success",
            "message": "KPIs pipeline completed successfully",
            "result": result
        }
    except Exception as e:
        metrics_collector.increment("pipeline_kpis_error")
        logger.error(f"KPIs pipeline failed: {str(e)}")
        
        alert_manager.create_alert(
            severity="error",
            title="KPIs Pipeline Failed",
            message=f"KPIs pipeline execution failed: {str(e)}"
        )
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline execution failed: {str(e)}"
        )


@app.post("/pipeline/site_grades/run", response_model=PipelineResponse)
@limiter.limit("10/minute")
async def run_site_grades_pipeline(request: Request, body: PipelineRequest):
    """Trigger the site grades pipeline."""
    from app.pipelines.site_grades_pipeline import run_site_grades_pipeline
    
    logger.info("Site grades pipeline triggered via API")
    
    try:
        result = run_site_grades_pipeline(
            batch_size=body.batch_size,
            skip_table_creation=body.skip_table_creation
        )
        metrics_collector.increment("pipeline_site_grades_success")
        
        return {
            "status": "success",
            "message": "Site grades pipeline completed successfully",
            "result": result
        }
    except Exception as e:
        metrics_collector.increment("pipeline_site_grades_error")
        logger.error(f"Site grades pipeline failed: {str(e)}")
        
        alert_manager.create_alert(
            severity="error",
            title="Site Grades Pipeline Failed",
            message=f"Site grades pipeline execution failed: {str(e)}"
        )
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline execution failed: {str(e)}"
        )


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
