"""
Node Agent models
"""
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AgentRunStatus(str, Enum):
    """Agent execution status"""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    FAILED = "failed"
    COMPLETED = "completed"


class NodeAgentDefinition(BaseModel):
    """Node type agent definition loaded from Neo4j"""
    node_type_name: str
    agent_md_content: str
    agent_enabled: bool = True
    agent_runtime_config: Dict[str, Any] = Field(default_factory=dict)
    # Metadata for context resolution
    schema_id: Optional[str] = None
    data_source: Optional[str] = None
    data_source_schema: Optional[str] = None


class AgentRunLog(BaseModel):
    """Single log entry for an agent run"""
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    level: str = "info"  # info, warn, error, debug
    message: str
    data: Optional[Dict[str, Any]] = None


class FeedbackItem(BaseModel):
    """User feedback queued for next agent cycle"""
    id: str = Field(default_factory=lambda: f"fb_{datetime.now().strftime('%Y%m%d%H%M%S')}")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    content: str
    applied: bool = False


class AgentRunState(BaseModel):
    """Runtime state of a node-type agent"""
    node_type_name: str
    status: AgentRunStatus = AgentRunStatus.IDLE
    started_at: Optional[str] = None
    last_run_at: Optional[str] = None
    run_count: int = 0
    last_error: Optional[str] = None
    logs: List[AgentRunLog] = Field(default_factory=list)
    feedback_queue: List[FeedbackItem] = Field(default_factory=list)
    pid: Optional[int] = None  # subprocess PID if running
