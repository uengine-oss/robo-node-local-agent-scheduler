"""
Node-Local Agent Scheduler - FastAPI Main Application
Polls Neo4j for ontology node types with Agents.md and executes DeepAgents
"""
from contextlib import asynccontextmanager
from typing import Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.services.scheduler import AgentScheduler
from app.routers import agents_router
from app.routers.agents import set_scheduler


# Global scheduler instance
scheduler: AgentScheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    global scheduler

    print("🚀 Node-Local Agent Scheduler starting...")
    print(f"  Neo4j: {settings.neo4j_uri}")
    print(f"  Domain Layer: {settings.domain_layer_url}")
    print(f"  Poll interval: {settings.poll_interval_seconds}s")

    scheduler = AgentScheduler()
    set_scheduler(scheduler)
    await scheduler.start()

    yield

    print("🛑 Node-Local Agent Scheduler shutting down...")
    if scheduler:
        await scheduler.stop()
    print("✓ Shutdown complete")


app = FastAPI(
    title="Node-Local Agent Scheduler",
    description=(
        "Polls Neo4j ontology node types with Agents.md definitions "
        "and executes DeepAgents as subprocesses. "
        "Provides live status, log streaming, stop/resume, and feedback APIs."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Router
app.include_router(agents_router)


@app.get("/")
async def root():
    return {
        "service": "Node-Local Agent Scheduler",
        "version": "0.1.0",
        "status": "running" if scheduler and scheduler.is_running else "stopped",
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "scheduler_running": scheduler.is_running if scheduler else False,
    }


@app.get("/status")
async def get_status() -> Dict:
    if not scheduler:
        return {"running": False}
    states = scheduler.runner.get_all_states()
    return {
        "running": scheduler.is_running,
        "agent_count": len(states),
        "agents": [
            {
                "node_type": s.node_type_name,
                "status": s.status.value,
                "run_count": s.run_count,
                "last_run_at": s.last_run_at,
            }
            for s in states
        ],
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
    )
