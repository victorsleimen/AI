"""
Monitoring and alerting utilities for BCAI application.
Provides metrics collection, health checks, and alerting capabilities.
"""

import time
import threading
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict, deque
from loguru import logger
from functools import wraps
import json


@dataclass
class Metric:
    """Represents a single metric data point."""
    name: str
    value: float
    timestamp: float = field(default_factory=time.time)
    labels: Dict[str, str] = field(default_factory=dict)
    metric_type: str = "gauge"  # gauge, counter, histogram


@dataclass
class Alert:
    """Represents an alert."""
    severity: str  # info, warning, error, critical
    title: str
    message: str
    timestamp: float = field(default_factory=time.time)
    labels: Dict[str, str] = field(default_factory=dict)
    resolved: bool = False


class MetricsCollector:
    """
    Collects and stores application metrics.
    """
    
    def __init__(self, max_history: int = 1000):
        """
        Initialize metrics collector.        
        Args:
            max_history: Maximum number of metrics to keep in history
        """
        self.metrics: Dict[str, deque] = defaultdict(lambda: deque(maxlen=max_history))
        self.counters: Dict[str, float] = defaultdict(float)
        self.gauges: Dict[str, float] = defaultdict(float)
        self._lock = threading.Lock()
    
    def increment(self, name: str, value: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        """
        Increment a counter metric.        
        Args:
            name: Metric name
            value: Value to increment by
            labels: Optional labels for the metric
        """
        with self._lock:
            self.counters[name] += value
            metric = Metric(
                name=name,
                value=self.counters[name],
                labels=labels or {},
                metric_type="counter"
            )
            self.metrics[name].append(metric)
    
    def set_gauge(self, name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        """
        Set a gauge metric.        
        Args:
            name: Metric name
            value: Value to set
            labels: Optional labels for the metric
        """
        with self._lock:
            self.gauges[name] = value
            metric = Metric(
                name=name,
                value=value,
                labels=labels or {},
                metric_type="gauge"
            )
            self.metrics[name].append(metric)
    
    def record_timing(self, name: str, duration: float, labels: Optional[Dict[str, str]] = None) -> None:
        """
        Record a timing metric.        
        Args:
            name: Metric name
            duration: Duration in seconds
            labels: Optional labels for the metric
        """
        with self._lock:
            metric = Metric(
                name=name,
                value=duration,
                labels=labels or {},
                metric_type="histogram"
            )
            self.metrics[name].append(metric)
    
    def get_metric(self, name: str) -> Optional[List[Metric]]:
        """
        Get all values for a metric.        
        Args:
            name: Metric name            
        Returns:
            List of metric values or None if not found
        """
        with self._lock:
            if name in self.metrics:
                return list(self.metrics[name])
            return None
    
    def get_all_metrics(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        Get all metrics in a serializable format.        
        Returns:
            Dictionary of all metrics
        """
        with self._lock:
            result = {}
            for name, metrics in self.metrics.items():
                result[name] = [
                    {
                        'name': m.name,
                        'value': m.value,
                        'timestamp': m.timestamp,
                        'labels': m.labels,
                        'type': m.metric_type
                    }
                    for m in metrics
                ]
            return result
    
    def reset(self) -> None:
        """Reset all metrics."""
        with self._lock:
            self.metrics.clear()
            self.counters.clear()
            self.gauges.clear()


class HealthChecker:
    """
    Performs health checks on various system components.
    """
    
    def __init__(self):
        """Initialize health checker."""
        self.checks: Dict[str, Callable[[], bool]] = {}
        self.last_results: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
    
    def register_check(self, name: str, check_func: Callable[[], bool]) -> None:
        """
        Register a health check.        
        Args:
            name: Check name
            check_func: Function that returns True if healthy
        """
        with self._lock:
            self.checks[name] = check_func
    
    def run_check(self, name: str) -> Dict[str, Any]:
        """
        Run a specific health check.        
        Args:
            name: Check name            
        Returns:
            Dictionary with check result
        """
        if name not in self.checks:
            return {
                'name': name,
                'status': 'unknown',
                'error': 'Check not registered'
            }
        
        start_time = time.time()
        try:
            is_healthy = self.checks[name]()
            duration = time.time() - start_time
            
            result = {
                'name': name,
                'status': 'healthy' if is_healthy else 'unhealthy',
                'duration': duration,
                'timestamp': time.time()
            }
            
            with self._lock:
                self.last_results[name] = result
            
            return result
            
        except Exception as e:
            duration = time.time() - start_time
            result = {
                'name': name,
                'status': 'error',
                'error': str(e),
                'duration': duration,
                'timestamp': time.time()
            }
            
            with self._lock:
                self.last_results[name] = result
            
            return result
    
    def run_all_checks(self) -> Dict[str, Any]:
        """
        Run all registered health checks.        
        Returns:
            Dictionary with all check results
        """
        results = {}
        overall_healthy = True
        
        for name in self.checks:
            result = self.run_check(name)
            results[name] = result
            if result['status'] != 'healthy':
                overall_healthy = False
        
        return {
            'status': 'healthy' if overall_healthy else 'unhealthy',
            'checks': results,
            'timestamp': time.time()
        }
    
    def get_last_results(self) -> Dict[str, Dict[str, Any]]:
        """
        Get last health check results.        
        Returns:
            Dictionary of last results
        """
        with self._lock:
            return self.last_results.copy()


class AlertManager:
    """
    Manages alerts and notifications.
    """
    
    def __init__(self, max_alerts: int = 1000):
        """
        Initialize alert manager.        
        Args:
            max_alerts: Maximum number of alerts to keep
        """
        self.alerts: deque = deque(maxlen=max_alerts)
        self.alert_rules: List[Callable[[], Optional[Alert]]] = []
        self.webhook_url: Optional[str] = None
        self._lock = threading.Lock()
    
    def set_webhook_url(self, url: str) -> None:
        """
        Set webhook URL for alert notifications.        
        Args:
            url: Webhook URL
        """
        self.webhook_url = url
        logger.info(f"Alert webhook URL set to: {url}")
    
    def add_alert_rule(self, rule_func: Callable[[], Optional[Alert]]) -> None:
        """
        Add an alert rule.        
        Args:
            rule_func: Function that returns an Alert if condition is met, None otherwise
        """
        self.alert_rules.append(rule_func)
    
    def create_alert(
        self,
        severity: str,
        title: str,
        message: str,
        labels: Optional[Dict[str, str]] = None
    ) -> Alert:
        """
        Create a new alert.        
        Args:
            severity: Alert severity (info, warning, error, critical)
            title: Alert title
            message: Alert message
            labels: Optional labels
            
        Returns:
            Created Alert object
        """
        alert = Alert(
            severity=severity,
            title=title,
            message=message,
            labels=labels or {}
        )
        
        with self._lock:
            self.alerts.append(alert)
        
        logger.warning(f"Alert created: [{severity.upper()}] {title} - {message}")
        
        # Send webhook notification if configured
        if self.webhook_url:
            self._send_webhook_notification(alert)
        
        return alert
    
    def _send_webhook_notification(self, alert: Alert) -> None:
        """
        Send webhook notification for an alert.        
        Args:
            alert: Alert to send notification for
        """
        if not self.webhook_url:
            return
        
        try:
            import requests
            payload = {
                'severity': alert.severity,
                'title': alert.title,
                'message': alert.message,
                'timestamp': alert.timestamp,
                'labels': alert.labels
            }
            
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=10
            )
            response.raise_for_status()
            logger.info(f"Webhook notification sent for alert: {alert.title}")
            
        except Exception as e:
            logger.error(f"Failed to send webhook notification: {str(e)}")
    
    def evaluate_rules(self) -> List[Alert]:
        """
        Evaluate all alert rules.        
        Returns:
            List of triggered alerts
        """
        triggered_alerts = []
        
        for rule_func in self.alert_rules:
            try:
                alert = rule_func()
                if alert:
                    with self._lock:
                        self.alerts.append(alert)
                    triggered_alerts.append(alert)
                    
                    # Send webhook notification if configured
                    if self.webhook_url:
                        self._send_webhook_notification(alert)
                        
            except Exception as e:
                logger.error(f"Error evaluating alert rule: {str(e)}")
        
        return triggered_alerts
    
    def get_alerts(
        self,
        severity: Optional[str] = None,
        since: Optional[float] = None,
        limit: int = 100
    ) -> List[Alert]:
        """
        Get alerts with optional filtering.        
        Args:
            severity: Filter by severity
            since: Filter by timestamp (only alerts after this time)
            limit: Maximum number of alerts to return
            
        Returns:
            List of alerts
        """
        with self._lock:
            alerts = list(self.alerts)
        
        # Filter by severity
        if severity:
            alerts = [a for a in alerts if a.severity == severity]
        
        # Filter by timestamp
        if since:
            alerts = [a for a in alerts if a.timestamp >= since]
        
        # Sort by timestamp (newest first) and limit
        alerts.sort(key=lambda a: a.timestamp, reverse=True)
        return alerts[:limit]
    
    def resolve_alert(self, alert_index: int) -> bool:
        """
        Resolve an alert by index.        
        Args:
            alert_index: Index of alert to resolve            
        Returns:
            True if alert was resolved, False otherwise
        """
        with self._lock:
            alerts_list = list(self.alerts)
            if 0 <= alert_index < len(alerts_list):
                # Need to replace the deque
                alerts_list[alert_index].resolved = True
                self.alerts = deque(alerts_list, maxlen=self.alerts.maxlen)
                return True
        return False


# Global instances
metrics_collector = MetricsCollector()
health_checker = HealthChecker()
alert_manager = AlertManager()


def track_metric(name: str, metric_type: str = "counter"):
    """
    Decorator to track function execution metrics.    
    Args:
        name: Metric name
        metric_type: Type of metric (counter, gauge, histogram)
        
    Returns:
        Decorator function
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                duration = time.time() - start_time
                
                if metric_type == "counter":
                    metrics_collector.increment(f"{name}_success")
                elif metric_type == "gauge":
                    metrics_collector.set_gauge(f"{name}_duration", duration)
                elif metric_type == "histogram":
                    metrics_collector.record_timing(f"{name}_duration", duration)
                
                return result
                
            except Exception as e:
                duration = time.time() - start_time
                metrics_collector.increment(f"{name}_error")
                
                if metric_type == "histogram":
                    metrics_collector.record_timing(f"{name}_error_duration", duration)
                
                raise
        
        return wrapper
    return decorator


def setup_default_alerts(db_manager) -> None:
    """
    Setup default alert rules.    
    Args:
        db_manager: Database manager instance
    """
    def check_database_health() -> Optional[Alert]:
        """Check database health and create alert if unhealthy."""
        if not db_manager.test_connection():
            return alert_manager.create_alert(
                severity="critical",
                title="Database Connection Failed",
                message="Unable to connect to the database",
                labels={"component": "database"}
            )
        return None
    
    alert_manager.add_alert_rule(check_database_health)


def get_system_status() -> Dict[str, Any]:
    """
    Get overall system status including metrics, health, and alerts.    
    Returns:
        Dictionary with system status
    """
    # Run all health checks
    health_results = health_checker.run_all_checks()
    
    # Add ML model health check
    ml_health = _check_ml_models()
    health_results['checks']['ml_models'] = ml_health
    
    # Determine overall status
    overall_healthy = all(
        check.get('status') == 'healthy' 
        for check in health_results.get('checks', {}).values()
    )
    health_results['status'] = 'healthy' if overall_healthy else 'degraded'
    
    return {
        'timestamp': time.time(),
        'health': health_results,
        'metrics': metrics_collector.get_all_metrics(),
        'recent_alerts': [
            {
                'severity': a.severity,
                'title': a.title,
                'message': a.message,
                'timestamp': a.timestamp,
                'resolved': a.resolved
            }
            for a in alert_manager.get_alerts(limit=10)
        ],
        'version': '2.0.0'
    }


def _check_ml_models() -> Dict[str, Any]:
    """
    Internal function to check ML model availability.
    
    Returns:
        Dictionary with ML model health status
    """
    try:
        from app.services.model_management import ModelManager
        
        manager = ModelManager()
        available_models = manager.list_models()
        
        return {
            'status': 'healthy' if available_models else 'warning',
            'models_available': list(available_models.keys()),
            'model_details': available_models,
            'timestamp': time.time()
        }
    except Exception as e:
        return {
            'status': 'error',
            'error': str(e),
            'timestamp': time.time()
        }
