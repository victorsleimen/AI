"""
Pipeline Enhancements for BCAI Application

Provides advanced pipeline features:
- Idempotency support
- Data validation
- Progress tracking
"""

from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import hashlib
import json
from loguru import logger


class PipelineStatus(str, Enum):
    """Pipeline execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class IdempotencyKey:
    """
    Idempotency key for pipeline operations.
    
    Ensures that the same pipeline run with the same parameters
    doesn't create duplicate data.
    """
    pipeline_name: str
    parameters: Dict[str, Any]
    created_at: datetime = field(default_factory=datetime.now)
    
    @property
    def key_hash(self) -> str:
        """Generate a unique hash for this idempotency key."""
        params_str = json.dumps(self.parameters, sort_keys=True, default=str)
        combined = f"{self.pipeline_name}:{params_str}"
        return hashlib.sha256(combined.encode()).hexdigest()[:16]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "pipeline_name": self.pipeline_name,
            "parameters": self.parameters,
            "created_at": self.created_at.isoformat(),
            "key_hash": self.key_hash
        }


class PipelineIdempotencyManager:
    """
    Manages idempotency for pipeline operations.
    
    Tracks pipeline runs to prevent duplicate data creation
    when pipelines are re-run with the same parameters.
    """
    
    def __init__(self):
        self._runs: Dict[str, Dict[str, Any]] = {}
    
    def check_idempotency(
        self,
        pipeline_name: str,
        parameters: Dict[str, Any]
    ) -> Optional[str]:
        """
        Check if a pipeline with these parameters has already run.
        
        Args:
            pipeline_name: Name of the pipeline
            parameters: Pipeline parameters
        
        Returns:
            Previous run ID if exists, None otherwise
        """
        key = self._generate_key(pipeline_name, parameters)
        
        if key in self._runs:
            run = self._runs[key]
            logger.info(
                f"Idempotent run detected for {pipeline_name}: "
                f"previous run ID = {run['run_id']}, status = {run['status']}"
            )
            return run['run_id']
        
        return None
    
    def record_run(
        self,
        pipeline_name: str,
        parameters: Dict[str, Any],
        run_id: str,
        status: PipelineStatus = PipelineStatus.PENDING
    ) -> None:
        """
        Record a pipeline run for idempotency tracking.
        
        Args:
            pipeline_name: Name of the pipeline
            parameters: Pipeline parameters
            run_id: Unique run ID
            status: Current status
        """
        key = self._generate_key(pipeline_name, parameters)
        self._runs[key] = {
            "run_id": run_id,
            "status": status.value,
            "started_at": datetime.now().isoformat(),
            "parameters": parameters
        }
        logger.debug(f"Recorded idempotency key for {pipeline_name}: {key}")
    
    def update_status(
        self,
        pipeline_name: str,
        parameters: Dict[str, Any],
        status: PipelineStatus
    ) -> None:
        """Update the status of a recorded pipeline run."""
        key = self._generate_key(pipeline_name, parameters)
        if key in self._runs:
            self._runs[key]["status"] = status.value
            self._runs[key]["completed_at"] = datetime.now().isoformat()
    
    def _generate_key(self, pipeline_name: str, parameters: Dict[str, Any]) -> str:
        """Generate unique key for pipeline + parameters."""
        params_str = json.dumps(parameters, sort_keys=True, default=str)
        combined = f"{pipeline_name}:{params_str}"
        return hashlib.sha256(combined.encode()).hexdigest()
    
    def clear_old_runs(self, max_age_hours: int = 24) -> int:
        """
        Clear old idempotency records.
        
        Args:
            max_age_hours: Maximum age of records to keep
        
        Returns:
            Number of records cleared
        """
        now = datetime.now()
        keys_to_remove = []
        
        for key, run in self._runs.items():
            if "started_at" in run:
                started = datetime.fromisoformat(run["started_at"])
                age_hours = (now - started).total_seconds() / 3600
                if age_hours > max_age_hours:
                    keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del self._runs[key]
        
        if keys_to_remove:
            logger.info(f"Cleared {len(keys_to_remove)} old idempotency records")
        
        return len(keys_to_remove)


class DataValidator:
    """
    Data validation for pipeline inputs and outputs.
    """
    
    @staticmethod
    def validate_site_grades(data: Dict[str, Any]) -> tuple[bool, List[str]]:
        """
        Validate site grades data.
        
        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []
        
        required_fields = [
            "linkId", "timestamp", "availability", 
            "ibDegradation", "obDegradation", "grade"
        ]
        
        for field in required_fields:
            if field not in data:
                errors.append(f"Missing required field: {field}")
        
        # Validate ranges
        if "availability" in data:
            if not 0 <= data["availability"] <= 1:
                errors.append("availability must be between 0 and 1")
        
        if "ibDegradation" in data:
            if not 0 <= data["ibDegradation"] <= 1:
                errors.append("ibDegradation must be between 0 and 1")
        
        if "obDegradation" in data:
            if not 0 <= data["obDegradation"] <= 1:
                errors.append("obDegradation must be between 0 and 1")
        
        if "grade" in data:
            if not 0 <= data["grade"] <= 10:
                errors.append("grade must be between 0 and 10")
        
        return len(errors) == 0, errors
    
    @staticmethod
    def validate_kpi_data(data: Dict[str, Any]) -> tuple[bool, List[str]]:
        """
        Validate KPI data.
        
        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []
        
        required_fields = ["kpiId", "timestamp", "avg"]
        
        for field in required_fields:
            if field not in data:
                errors.append(f"Missing required field: {field}")
        
        # Validate numeric fields
        numeric_fields = ["avg", "min", "max"]
        for field in numeric_fields:
            if field in data and data[field] is not None:
                if not isinstance(data[field], (int, float)):
                    errors.append(f"{field} must be numeric")
        
        return len(errors) == 0, errors
    
    @staticmethod
    def validate_batch(
        records: List[Dict[str, Any]],
        validator: Callable[[Dict[str, Any]], tuple[bool, List[str]]]
    ) -> tuple[bool, List[Dict[str, Any]]]:
        """
        Validate a batch of records.
        
        Args:
            records: List of records to validate
            validator: Validation function
        
        Returns:
            Tuple of (all_valid, invalid_records)
        """
        invalid_records = []
        
        for i, record in enumerate(records):
            is_valid, errors = validator(record)
            if not is_valid:
                invalid_records.append({
                    "index": i,
                    "record": record,
                    "errors": errors
                })
        
        return len(invalid_records) == 0, invalid_records


# Global idempotency manager instance
idempotency_manager = PipelineIdempotencyManager()
