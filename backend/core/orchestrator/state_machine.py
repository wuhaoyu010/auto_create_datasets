# backend/core/orchestrator/state_machine.py
from enum import Enum

class TaskState(Enum):
    CREATED = "CREATED"
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    FAILED_FINAL = "FAILED_FINAL"
    REVIEW_PENDING = "REVIEW_PENDING"
    REJECTED = "REJECTED"
    ARCHIVED = "ARCHIVED"

class NodeState(Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"