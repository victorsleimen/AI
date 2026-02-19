import time
import uuid
from enum import Enum
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from loguru import logger

class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"

@dataclass
class TaskInfo:
    task_id: str
    name: str
    status: TaskStatus = TaskStatus.PENDING
    start_time: float = field(default_factory=time.time)
    end_time: Optional[float] = None
    result: Any = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "name": self.name,
            "status": self.status.value,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": (self.end_time - self.start_time) if self.end_time is not None else (time.time() - self.start_time),
            "result": self.result,
            "error": self.error
        }

class TaskManager:
    _instance = None
    _tasks: Dict[str, TaskInfo] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(TaskManager, cls).__new__(cls)
        return cls._instance

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = TaskManager()
        return cls._instance

    def create_task(self, name: str) -> str:
        task_id = str(uuid.uuid4())
        self._tasks[task_id] = TaskInfo(task_id=task_id, name=name)
        logger.info(f"Task created: {name} [ID: {task_id}]")
        return task_id

    def update_task(
        self, 
        task_id: str, 
        status: TaskStatus, 
        result: Any = None, 
        error: Optional[str] = None
    ):
        if task_id in self._tasks:
            task = self._tasks[task_id]
            task.status = status
            if status in [TaskStatus.SUCCESS, TaskStatus.FAILED]:
                task.end_time = time.time()
            if result is not None:
                task.result = result
            if error is not None:
                task.error = error
            logger.info(f"Task updated: {task.name} [ID: {task_id}] -> {status.value}")

    def get_task(self, task_id: str) -> Optional[TaskInfo]:
        return self._tasks.get(task_id)

    def get_all_tasks(self) -> Dict[str, TaskInfo]:
        return self._tasks

task_manager = TaskManager.get_instance()
