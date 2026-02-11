"""
Custom exception classes for BCAI application.
Provides structured error handling with error codes and messages.
"""

from typing import Optional, Any
from enum import Enum


class ErrorCode(str, Enum):
    """Error codes for different types of exceptions."""
    
    # Database errors (1000-1099)
    DATABASE_CONNECTION_ERROR = "DB_1000"
    DATABASE_QUERY_ERROR = "DB_1001"
    DATABASE_TRANSACTION_ERROR = "DB_1002"
    DATABASE_CONSTRAINT_ERROR = "DB_1003"
    DATABASE_TIMEOUT_ERROR = "DB_1004"
    
    # API errors (2000-2099)
    API_CONNECTION_ERROR = "API_2000"
    API_TIMEOUT_ERROR = "API_2001"
    API_RATE_LIMIT_ERROR = "API_2002"
    API_AUTHENTICATION_ERROR = "API_2003"
    API_RESPONSE_ERROR = "API_2004"
    
    # Pipeline errors (3000-3099)
    PIPELINE_EXECUTION_ERROR = "PIPE_3000"
    PIPELINE_VALIDATION_ERROR = "PIPE_3001"
    PIPELINE_DATA_ERROR = "PIPE_3002"
    PIPELINE_CONFIG_ERROR = "PIPE_3003"
    
    # Configuration errors (4000-4099)
    CONFIG_MISSING_ERROR = "CFG_4000"
    CONFIG_INVALID_ERROR = "CFG_4001"
    CONFIG_ENV_ERROR = "CFG_4002"
    
    # Security errors (5000-5099)
    SECURITY_AUTHENTICATION_ERROR = "SEC_5000"
    SECURITY_AUTHORIZATION_ERROR = "SEC_5001"
    SECURITY_TOKEN_ERROR = "SEC_5002"
    
    # Validation errors (6000-6099)
    VALIDATION_ERROR = "VAL_6000"
    VALIDATION_SCHEMA_ERROR = "VAL_6001"
    VALIDATION_TYPE_ERROR = "VAL_6002"
    
    # General errors (9000-9099)
    INTERNAL_ERROR = "GEN_9000"
    NOT_FOUND_ERROR = "GEN_9001"
    CONFLICT_ERROR = "GEN_9002"


class BCAIException(Exception):
    """Base exception class for all BCAI exceptions."""
    
    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.INTERNAL_ERROR,
        details: Optional[dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        self.original_exception = original_exception
        super().__init__(self.message)
    
    def to_dict(self) -> dict[str, Any]:
        """Convert exception to dictionary for API responses."""
        return {
            "error": {
                "code": self.code.value,
                "message": self.message,
                "details": self.details
            }
        }
    
    def __str__(self) -> str:
        if self.original_exception:
            return f"[{self.code.value}] {self.message} (Caused by: {type(self.original_exception).__name__}: {str(self.original_exception)})"
        return f"[{self.code.value}] {self.message}"


class DatabaseException(BCAIException):
    """Exception raised for database-related errors."""
    
    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.DATABASE_CONNECTION_ERROR,
        details: Optional[dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        super().__init__(message, code, details, original_exception)


class APIException(BCAIException):
    """Exception raised for API-related errors."""
    
    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.API_CONNECTION_ERROR,
        details: Optional[dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        super().__init__(message, code, details, original_exception)


class PipelineException(BCAIException):
    """Exception raised for pipeline-related errors."""
    
    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.PIPELINE_EXECUTION_ERROR,
        details: Optional[dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        super().__init__(message, code, details, original_exception)


class ConfigurationException(BCAIException):
    """Exception raised for configuration-related errors."""
    
    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.CONFIG_MISSING_ERROR,
        details: Optional[dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        super().__init__(message, code, details, original_exception)


class SecurityException(BCAIException):
    """Exception raised for security-related errors."""
    
    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.SECURITY_AUTHENTICATION_ERROR,
        details: Optional[dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        super().__init__(message, code, details, original_exception)


class ValidationException(BCAIException):
    """Exception raised for validation-related errors."""
    
    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.VALIDATION_ERROR,
        details: Optional[dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        super().__init__(message, code, details, original_exception)


class NotFoundException(BCAIException):
    """Exception raised when a resource is not found."""
    
    def __init__(
        self,
        message: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[Any] = None
    ):
        details = {}
        if resource_type:
            details["resource_type"] = resource_type
        if resource_id:
            details["resource_id"] = str(resource_id)
        super().__init__(message, ErrorCode.NOT_FOUND_ERROR, details)


class ConflictException(BCAIException):
    """Exception raised when a conflict occurs (e.g., duplicate resource)."""
    
    def __init__(
        self,
        message: str,
        details: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, ErrorCode.CONFLICT_ERROR, details)


def handle_exception(exception: Exception) -> BCAIException:
    """
    Convert a generic exception to a BCAIException.    
    Args:
        exception: The original exception        
    Returns:
        A BCAIException with appropriate error code
    """
    if isinstance(exception, BCAIException):
        return exception
    
    # Map common exceptions to BCAI exceptions
    exception_type = type(exception).__name__
    exception_message = str(exception)
    
    if "Connection" in exception_type or "OperationalError" in exception_type:
        return DatabaseException(
            message="Database connection failed",
            code=ErrorCode.DATABASE_CONNECTION_ERROR,
            original_exception=exception
        )
    elif "Timeout" in exception_type:
        return DatabaseException(
            message="Database operation timed out",
            code=ErrorCode.DATABASE_TIMEOUT_ERROR,
            original_exception=exception
        )
    elif "IntegrityError" in exception_type:
        return DatabaseException(
            message="Database constraint violation",
            code=ErrorCode.DATABASE_CONSTRAINT_ERROR,
            original_exception=exception
        )
    elif "requests" in exception_type.lower() or "HTTP" in exception_type:
        return APIException(
            message="API request failed",
            code=ErrorCode.API_CONNECTION_ERROR,
            original_exception=exception
        )
    elif "Timeout" in exception_type:
        return APIException(
            message="API request timed out",
            code=ErrorCode.API_TIMEOUT_ERROR,
            original_exception=exception
        )
    else:
        return BCAIException(
            message=f"An unexpected error occurred: {exception_message}",
            code=ErrorCode.INTERNAL_ERROR,
            original_exception=exception
        )
