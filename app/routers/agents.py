"""
Node-local agent scheduler REST + SSE API
"""
import asyncio
import json
import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.models import AgentRunLog, AgentRunState, FeedbackItem

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agents", tags=["Node Agents"])


# ------------------------------------------------------------------
# Request / Response models
# ------------------------------------------------------------------

class FeedbackRequest(BaseModel):
    content: str


class ControlRequest(BaseModel):
    action: str  # "stop" | "pause" | "resume"


class AgentStateResponse(BaseModel):
    node_type_name: str
    status: str
    started_at: Optional[str] = None
    last_run_at: Optional[str] = None
    run_count: int = 0
    last_error: Optional[str] = None
    feedback_queue_size: int = 0
    log_count: int = 0


# ------------------------------------------------------------------
# Helpers to access scheduler (injected at startup)
# ------------------------------------------------------------------

_scheduler = None


def set_scheduler(scheduler):
    global _scheduler
    _scheduler = scheduler


def _get_scheduler():
    if _scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")
    return _scheduler


# ------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------

@router.get("", response_model=List[AgentStateResponse])
async def list_agents():
    """List all discovered agent states"""
    sched = _get_scheduler()
    states = sched.runner.get_all_states()

    # Also include agents from registry that haven't run yet
    try:
        defs = await sched.registry.get_enabled_agents()
        known = {s.node_type_name for s in states}
        for d in defs:
            if d.node_type_name not in known:
                states.append(sched.runner.get_state(d.node_type_name))
    except Exception:
        pass

    return [
        AgentStateResponse(
            node_type_name=s.node_type_name,
            status=s.status.value,
            started_at=s.started_at,
            last_run_at=s.last_run_at,
            run_count=s.run_count,
            last_error=s.last_error,
            feedback_queue_size=len([f for f in s.feedback_queue if not f.applied]),
            log_count=len(s.logs),
        )
        for s in states
    ]


@router.get("/{node_type}", response_model=AgentStateResponse)
async def get_agent_state(node_type: str):
    """Get state for a specific agent"""
    sched = _get_scheduler()
    state = sched.runner.get_state(node_type)
    return AgentStateResponse(
        node_type_name=state.node_type_name,
        status=state.status.value,
        started_at=state.started_at,
        last_run_at=state.last_run_at,
        run_count=state.run_count,
        last_error=state.last_error,
        feedback_queue_size=len([f for f in state.feedback_queue if not f.applied]),
        log_count=len(state.logs),
    )


@router.post("/{node_type}/run")
async def trigger_run(node_type: str):
    """Manually trigger an agent run"""
    sched = _get_scheduler()
    try:
        await sched.run_single(node_type)
        return {"status": "completed", "node_type": node_type}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{node_type}/control")
async def control_agent(node_type: str, request: ControlRequest):
    """Stop / pause / resume an agent"""
    sched = _get_scheduler()
    runner = sched.runner
    if request.action == "stop":
        await runner.stop_agent(node_type)
    elif request.action == "pause":
        await runner.pause_agent(node_type)
    elif request.action == "resume":
        await runner.resume_agent(node_type)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown action: {request.action}")
    state = runner.get_state(node_type)
    return {"status": state.status.value, "node_type": node_type}


@router.post("/{node_type}/feedback", response_model=FeedbackItem)
async def submit_feedback(node_type: str, request: FeedbackRequest):
    """Enqueue feedback for next agent cycle"""
    sched = _get_scheduler()
    item = sched.runner.enqueue_feedback(node_type, request.content)
    return item


@router.get("/{node_type}/logs")
async def get_logs(node_type: str, limit: int = 50):
    """Get recent logs for an agent"""
    sched = _get_scheduler()
    state = sched.runner.get_state(node_type)
    return state.logs[-limit:]


@router.get("/{node_type}/logs/stream")
async def stream_logs(node_type: str, request: Request):
    """SSE stream of agent logs"""
    sched = _get_scheduler()
    queue: asyncio.Queue = asyncio.Queue()

    def on_log(log: AgentRunLog):
        queue.put_nowait(log)

    sched.runner.add_log_callback(node_type, on_log)

    async def event_generator():
        try:
            # Send existing recent logs first
            state = sched.runner.get_state(node_type)
            for log in state.logs[-20:]:
                data = json.dumps(log.model_dump(), ensure_ascii=False)
                yield f"data: {data}\n\n"

            # Stream new logs
            while True:
                if await request.is_disconnected():
                    break
                try:
                    log = await asyncio.wait_for(queue.get(), timeout=30.0)
                    data = json.dumps(log.model_dump(), ensure_ascii=False)
                    yield f"data: {data}\n\n"
                except asyncio.TimeoutError:
                    yield f": keepalive\n\n"
        finally:
            sched.runner.remove_log_callback(node_type, on_log)

    return StreamingResponse(
        event_generator(), media_type="text/event-stream"
    )
