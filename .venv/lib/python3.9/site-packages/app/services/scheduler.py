"""
Agent Polling Scheduler
Continuously polls Neo4j for enabled agents and runs them in sequence.
"""
import asyncio
import logging
from datetime import datetime
from typing import Optional

from app.config import settings
from app.models import AgentRunLog
from app.services.neo4j_registry import Neo4jAgentRegistry
from app.services.agent_runner import AgentRunner

logger = logging.getLogger(__name__)


class AgentScheduler:
    """Polling scheduler that discovers and executes node-type agents"""

    def __init__(self):
        self.registry = Neo4jAgentRegistry()
        self.runner = AgentRunner(self.registry)
        self._task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self):
        """Start the polling loop"""
        await self.registry.connect()
        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info(
            "Agent scheduler started (poll every %ds)", settings.poll_interval_seconds
        )

    async def stop(self):
        """Stop the polling loop"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.registry.close()
        logger.info("Agent scheduler stopped")

    @property
    def is_running(self) -> bool:
        return self._running

    async def _poll_loop(self):
        """Main polling loop"""
        while self._running:
            try:
                agents = await self.registry.get_enabled_agents()
                logger.info(
                    "[%s] Poll: %d agents found",
                    datetime.now().strftime("%H:%M:%S"),
                    len(agents),
                )

                for agent_def in agents:
                    if not self._running:
                        break
                    try:
                        await self.runner.run_agent(agent_def)
                    except Exception as e:
                        logger.error(
                            "Error running agent %s: %s",
                            agent_def.node_type_name,
                            e,
                        )

            except Exception as e:
                logger.error("Poll loop error: %s", e)

            # Wait before next cycle
            await asyncio.sleep(settings.poll_interval_seconds)

    async def run_single(self, node_type_name: str):
        """Manually trigger a single agent run"""
        agent_def = await self.registry.get_agent(node_type_name)
        if not agent_def:
            raise ValueError(f"No agent definition found for {node_type_name}")
        await self.runner.run_agent(agent_def)
