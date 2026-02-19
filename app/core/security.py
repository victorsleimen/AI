"""
Security utilities for BCAI application.
Provides security headers and basic session management.
"""

import os
from typing import Dict, Optional
from loguru import logger
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import requests
from app.core.exceptions import SecurityException, ErrorCode


class SecurityHeaders:
    """
    Provides security headers for HTTP responses.
    """
    
    @staticmethod
    def get_headers(
        csp: Optional[str] = None,
        hsts_max_age: int = 31536000,
        include_subdomains: bool = True,
        preload: bool = True
    ) -> Dict[str, str]:
        """
        Get security headers for HTTP responses.        
        Args:
            csp: Content Security Policy string
            hsts_max_age: HSTS max-age in seconds (default: 1 year)
            include_subdomains: Include subdomains in HSTS
            preload: Include preload directive in HSTS
            
        Returns:
            Dictionary of security headers
        """
        headers = {
            # X-Content-Type-Options: Prevent MIME type sniffing
            "X-Content-Type-Options": "nosniff",
            
            # X-Frame-Options: Prevent clickjacking
            "X-Frame-Options": "DENY",
            
            # X-XSS-Protection: Enable XSS filter
            "X-XSS-Protection": "1; mode=block",
            
            # Referrer-Policy: Control referrer information
            "Referrer-Policy": "strict-origin-when-cross-origin",
            
            # Permissions-Policy: Control browser features
            "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
            
            # Strict-Transport-Security (HSTS)
            "Strict-Transport-Security": (
                f"max-age={hsts_max_age}"
                f"{'; includeSubDomains' if include_subdomains else ''}"
                f"{'; preload' if preload else ''}"
            ),
            
            # Content-Security-Policy (Allowing Swagger CDNs)
            "Content-Security-Policy": csp or (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: https:; "
                "font-src 'self' data:; "
                "connect-src 'self'; "
                "frame-ancestors 'none';"
            ),
            
            # Cache-Control for sensitive endpoints
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            
            # Pragma (for HTTP/1.0 clients)
            "Pragma": "no-cache"
        }
        
        return headers


class SecretsManager:
    """
    Manages secrets and sensitive configuration.
    """
    
    @staticmethod
    def get_secret(
        key: str,
        default: Optional[str] = None,
        required: bool = True
    ) -> Optional[str]:
        """
        Get a secret from environment variables.        
        Args:
            key: Environment variable key
            default: Default value if key not found
            required: Whether the secret is required            
        Returns:
            Secret value or default            
        Raises:
            SecurityException: If required secret is not found
        """
        value = os.environ.get(key, default)
        
        if required and value is None:
            raise SecurityException(
                message=f"Required secret not found: {key}",
                code=ErrorCode.SECURITY_AUTHENTICATION_ERROR,
                details={"key": key}
            )
        
        # Log warning if using default value
        if value is None and default is not None:
            logger.warning(f"Using default value for secret: {key}")
        
        return value
    
    @staticmethod
    def mask_sensitive_data(data: str, mask_char: str = "*", visible_chars: int = 4) -> str:
        """
        Mask sensitive data for logging.        
        Args:
            data: Sensitive data to mask
            mask_char: Character to use for masking
            visible_chars: Number of characters to keep visible at start and end            
        Returns:
            Masked string
        """
        if not data or len(data) <= visible_chars * 2:
            return mask_char * len(data) if data else ""
        
        return (
            data[:visible_chars] +
            mask_char * (len(data) - visible_chars * 2) +
            data[-visible_chars:]
        )
    
    @staticmethod
    def validate_url(url: str) -> bool:
        """
        Validate URL for security issues.        
        Args:
            url: URL to validate            
        Returns:
            True if URL is safe, False otherwise
        """
        # Check for localhost in production
        if "localhost" in url or "127.0.0.1" in url:
            logger.warning(f"Localhost URL detected: {url}")
        
        # Check for HTTP instead of HTTPS
        if url.startswith("http://"):
            logger.warning(f"Insecure HTTP URL detected: {url}")
            return False
        
        # Check for credentials in URL
        if "@" in url and ":" in url.split("@")[0]:
            logger.warning(f"Credentials detected in URL: {url}")
            return False
        
        return True


class RateLimiter:
    """
    Simple in-memory rate limiter for API calls.
    """
    
    def __init__(self, max_calls: int = 100, period: int = 60):
        """
        Initialize rate limiter.        
        Args:
            max_calls: Maximum number of calls allowed
            period: Time period in seconds
        """
        self.max_calls = max_calls
        self.period = period
        self.calls: Dict[str, list] = {}
    
    def is_allowed(self, identifier: str) -> bool:
        """
        Check if a call is allowed for the given identifier.        
        Args:
            identifier: Unique identifier (e.g., IP address, API key)            
        Returns:
            True if call is allowed, False otherwise
        """
        import time
        
        current_time = time.time()
        
        # Clean up old calls
        if identifier in self.calls:
            self.calls[identifier] = [
                call_time for call_time in self.calls[identifier]
                if current_time - call_time < self.period
            ]
        else:
            self.calls[identifier] = []
        
        # Check if limit exceeded
        if len(self.calls[identifier]) >= self.max_calls:
            logger.warning(f"Rate limit exceeded for {identifier}")
            return False
        
        # Record this call
        self.calls[identifier].append(current_time)
        return True
    
    def get_remaining_calls(self, identifier: str) -> int:
        """
        Get remaining calls for the given identifier.        
        Args:
            identifier: Unique identifier            
        Returns:
            Number of remaining calls
        """
        if identifier not in self.calls:
            return self.max_calls
        
        import time
        current_time = time.time()
        
        # Clean up old calls
        self.calls[identifier] = [
            call_time for call_time in self.calls[identifier]
            if current_time - call_time < self.period
        ]
        
        return max(0, self.max_calls - len(self.calls[identifier]))


def create_ssl_session(
    timeout: int = 30,
    max_retries: int = 3,
    verify_ssl: bool = None
) -> requests.Session:
    """
    Create a requests session with SSL verification configuration.
    
    Args:
        timeout: Request timeout in seconds
        max_retries: Maximum number of retries
        verify_ssl: SSL verification (defaults to settings.ssl_verify)
        
    Returns:
        Configured requests Session object
    """
    from app.core.config import settings
    
    session = requests.Session()
    
    # Configure retry strategy
    retry_strategy = Retry(
        total=max_retries,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["HEAD", "GET", "OPTIONS", "POST", "PUT", "DELETE"]
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    
    # Use SSL verification from settings (default to True for security)
    if verify_ssl is None:
        verify_ssl = settings.ssl_verify
    
    session.verify = verify_ssl
    
    if not verify_ssl:
        logger.warning("SSL verification is DISABLED - this is insecure for production!")
    else:
        logger.info("SSL verification is enabled")
    
    # Set default timeout
    session.timeout = timeout
    
    return session
