"""
Neo4j Node-Type Agent Registry
Discovers and loads node types that have agentMdContent defined.
"""
import json
import logging
from typing import List, Optional

from neo4j import AsyncGraphDatabase

from app.config import settings
from app.models import NodeAgentDefinition

logger = logging.getLogger(__name__)


class Neo4jAgentRegistry:
    """Discovers runnable node-type agents from Neo4j"""

    def __init__(self):
        self.driver = None

    async def connect(self):
        self.driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )

    async def close(self):
        if self.driver:
            await self.driver.close()

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------

    async def get_enabled_agents(self) -> List[NodeAgentDefinition]:
        """Return all node types that have agentMdContent and agentEnabled=true"""
        query = """
        MATCH (t:Table:ObjectType)
        WHERE t.agentMdContent IS NOT NULL
          AND t.agentMdContent <> ''
          AND coalesce(t.agentEnabled, true) = true
        RETURN t.name           AS name,
               t.agentMdContent AS agentMdContent,
               t.agentEnabled   AS agentEnabled,
               t.agentRuntimeConfig AS agentRuntimeConfig,
               t.dataSource     AS dataSource,
               t.dataSourceSchema AS dataSourceSchema
        """
        agents: List[NodeAgentDefinition] = []
        async with self.driver.session() as session:
            result = await session.run(query)
            records = await result.data()
            for r in records:
                runtime_cfg = {}
                if r.get("agentRuntimeConfig"):
                    try:
                        runtime_cfg = json.loads(r["agentRuntimeConfig"])
                    except Exception:
                        pass
                agents.append(
                    NodeAgentDefinition(
                        node_type_name=r["name"],
                        agent_md_content=r["agentMdContent"],
                        agent_enabled=r.get("agentEnabled", True),
                        agent_runtime_config=runtime_cfg,
                        data_source=r.get("dataSource"),
                        data_source_schema=r.get("dataSourceSchema"),
                    )
                )
        logger.info("Discovered %d enabled node-type agents", len(agents))
        return agents

    async def get_agent(self, node_type_name: str) -> Optional[NodeAgentDefinition]:
        """Load a single node-type agent definition"""
        query = """
        MATCH (t:Table:ObjectType {name: $name})
        WHERE t.agentMdContent IS NOT NULL AND t.agentMdContent <> ''
        RETURN t.name           AS name,
               t.agentMdContent AS agentMdContent,
               t.agentEnabled   AS agentEnabled,
               t.agentRuntimeConfig AS agentRuntimeConfig,
               t.dataSource     AS dataSource,
               t.dataSourceSchema AS dataSourceSchema
        """
        async with self.driver.session() as session:
            result = await session.run(query, name=node_type_name)
            record = await result.single()
            if not record:
                return None
            runtime_cfg = {}
            if record.get("agentRuntimeConfig"):
                try:
                    runtime_cfg = json.loads(record["agentRuntimeConfig"])
                except Exception:
                    pass
            return NodeAgentDefinition(
                node_type_name=record["name"],
                agent_md_content=record["agentMdContent"],
                agent_enabled=record.get("agentEnabled", True),
                agent_runtime_config=runtime_cfg,
                data_source=record.get("dataSource"),
                data_source_schema=record.get("dataSourceSchema"),
            )

    # ------------------------------------------------------------------
    # Run-state persistence helpers
    # ------------------------------------------------------------------

    async def save_run_state(
        self, node_type_name: str, status: str, last_error: Optional[str] = None
    ):
        """Persist minimal run-state back to the node for dashboard queries"""
        query = """
        MATCH (t:Table:ObjectType {name: $name})
        SET t.agentLastStatus = $status,
            t.agentLastRunAt  = datetime(),
            t.agentLastError  = $lastError
        """
        async with self.driver.session() as session:
            await session.run(
                query, name=node_type_name, status=status, lastError=last_error or ""
            )
