"""
DeepAgent Runner
Executes node-type agents as subprocesses with timeout and feedback support.
"""
import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from app.config import settings
from app.models import (
    AgentRunLog,
    AgentRunState,
    AgentRunStatus,
    FeedbackItem,
    NodeAgentDefinition,
)
from app.services.neo4j_registry import Neo4jAgentRegistry

logger = logging.getLogger(__name__)


class AgentRunner:
    """Manages execution of node-type DeepAgents"""

    def __init__(self, registry: Neo4jAgentRegistry):
        self.registry = registry
        self._states: Dict[str, AgentRunState] = {}
        self._processes: Dict[str, asyncio.subprocess.Process] = {}
        self._log_callbacks: Dict[str, List[Callable]] = {}

    # ------------------------------------------------------------------
    # State accessors
    # ------------------------------------------------------------------

    def get_state(self, node_type: str) -> AgentRunState:
        if node_type not in self._states:
            self._states[node_type] = AgentRunState(node_type_name=node_type)
        return self._states[node_type]

    def get_all_states(self) -> List[AgentRunState]:
        return list(self._states.values())

    # ------------------------------------------------------------------
    # Log streaming
    # ------------------------------------------------------------------

    def add_log_callback(self, node_type: str, cb: Callable):
        self._log_callbacks.setdefault(node_type, []).append(cb)

    def remove_log_callback(self, node_type: str, cb: Callable):
        cbs = self._log_callbacks.get(node_type, [])
        if cb in cbs:
            cbs.remove(cb)

    def _emit_log(self, node_type: str, log: AgentRunLog):
        state = self.get_state(node_type)
        state.logs.append(log)
        # Keep last 200 logs in memory
        if len(state.logs) > 200:
            state.logs = state.logs[-200:]
        for cb in self._log_callbacks.get(node_type, []):
            try:
                cb(log)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Feedback queue
    # ------------------------------------------------------------------

    def enqueue_feedback(self, node_type: str, content: str) -> FeedbackItem:
        item = FeedbackItem(content=content)
        state = self.get_state(node_type)
        state.feedback_queue.append(item)
        self._emit_log(
            node_type,
            AgentRunLog(level="info", message=f"Feedback queued: {content[:80]}"),
        )
        return item

    def _consume_feedback(self, node_type: str) -> List[FeedbackItem]:
        state = self.get_state(node_type)
        pending = [fb for fb in state.feedback_queue if not fb.applied]
        for fb in pending:
            fb.applied = True
        return pending

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    async def run_agent(self, definition: NodeAgentDefinition):
        """Execute a single agent run as a subprocess"""
        node_type = definition.node_type_name
        state = self.get_state(node_type)

        if state.status == AgentRunStatus.RUNNING:
            logger.warning("%s already running, skipping", node_type)
            return

        if state.status == AgentRunStatus.PAUSED:
            logger.info("%s is paused, skipping", node_type)
            return

        state.status = AgentRunStatus.RUNNING
        state.started_at = datetime.now().isoformat()
        self._emit_log(
            node_type,
            AgentRunLog(level="info", message=f"Starting agent run for {node_type}"),
        )

        # Consume queued feedback for this cycle
        feedback_items = self._consume_feedback(node_type)
        feedback_text = ""
        if feedback_items:
            feedback_text = "\n\n## User Feedback (apply this cycle)\n" + "\n".join(
                f"- {fb.content}" for fb in feedback_items
            )
            self._emit_log(
                node_type,
                AgentRunLog(
                    level="info",
                    message=f"Applying {len(feedback_items)} feedback items",
                ),
            )

        try:
            # Write agent instruction to temp file for subprocess
            full_md = definition.agent_md_content + feedback_text

            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".md", delete=False, prefix=f"agent_{node_type}_"
            ) as f:
                f.write(full_md)
                agent_md_path = f.name

            # Build subprocess command — use deepagents CLI if available,
            # otherwise fall back to a simple Python runner script
            runner_script = os.path.join(
                os.path.dirname(__file__), "..", "runner", "run_deepagent.py"
            )

            env = {
                **os.environ,
                "AGENT_MD_PATH": agent_md_path,
                "NODE_TYPE_NAME": node_type,
                "OPENAI_API_KEY": settings.openai_api_key,
                "NEO4J_URI": settings.neo4j_uri,
                "NEO4J_USER": settings.neo4j_user,
                "NEO4J_PASSWORD": settings.neo4j_password,
                "DOMAIN_LAYER_URL": settings.domain_layer_url,
                "AGENT_SCHEDULER_URL": settings.agent_scheduler_url,
            }

            if definition.data_source:
                env["DATA_SOURCE"] = definition.data_source
            if definition.data_source_schema:
                env["DATA_SOURCE_SCHEMA"] = definition.data_source_schema
            if definition.agent_runtime_config:
                env["AGENT_RUNTIME_CONFIG"] = json.dumps(
                    definition.agent_runtime_config
                )

            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                runner_script,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=env,
            )

            state.pid = proc.pid
            self._processes[node_type] = proc

            # Stream stdout
            async def _read_output():
                while True:
                    line = await proc.stdout.readline()
                    if not line:
                        break
                    text = line.decode("utf-8", errors="replace").rstrip()
                    self._emit_log(
                        node_type, AgentRunLog(level="info", message=text)
                    )

            try:
                await asyncio.wait_for(
                    _read_output(),
                    timeout=settings.agent_execution_timeout_seconds,
                )
                await proc.wait()
            except asyncio.TimeoutError:
                proc.terminate()
                await proc.wait()
                self._emit_log(
                    node_type,
                    AgentRunLog(level="error", message="Agent execution timed out"),
                )
                state.last_error = "Timeout"

            return_code = proc.returncode
            if return_code == 0:
                state.status = AgentRunStatus.IDLE
                self._emit_log(
                    node_type,
                    AgentRunLog(level="info", message="Agent run completed successfully"),
                )
            else:
                state.status = AgentRunStatus.FAILED
                state.last_error = f"Exit code {return_code}"
                self._emit_log(
                    node_type,
                    AgentRunLog(
                        level="error",
                        message=f"Agent run failed with exit code {return_code}",
                    ),
                )

            # Persist state to Neo4j
            await self.registry.save_run_state(
                node_type, state.status.value, state.last_error
            )

        except Exception as e:
            state.status = AgentRunStatus.FAILED
            state.last_error = str(e)
            self._emit_log(
                node_type,
                AgentRunLog(level="error", message=f"Agent run error: {e}"),
            )
            await self.registry.save_run_state(node_type, "failed", str(e))

        finally:
            state.last_run_at = datetime.now().isoformat()
            state.run_count += 1
            state.pid = None
            self._processes.pop(node_type, None)
            # Clean up temp file
            try:
                os.unlink(agent_md_path)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Control
    # ------------------------------------------------------------------

    async def stop_agent(self, node_type: str):
        state = self.get_state(node_type)
        proc = self._processes.get(node_type)
        if proc:
            proc.terminate()
            self._emit_log(
                node_type, AgentRunLog(level="warn", message="Agent stopped by user")
            )
        state.status = AgentRunStatus.STOPPED

    async def pause_agent(self, node_type: str):
        state = self.get_state(node_type)
        state.status = AgentRunStatus.PAUSED
        self._emit_log(
            node_type, AgentRunLog(level="info", message="Agent paused by user")
        )

    async def resume_agent(self, node_type: str):
        state = self.get_state(node_type)
        if state.status == AgentRunStatus.PAUSED:
            state.status = AgentRunStatus.IDLE
            self._emit_log(
                node_type,
                AgentRunLog(level="info", message="Agent resumed, will run on next cycle"),
            )
