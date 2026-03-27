"""
Tests for node-local-agent-scheduler models
"""
from app.models.agent import (
    AgentRunState,
    AgentRunStatus,
    AgentRunLog,
    FeedbackItem,
    NodeAgentDefinition,
)


def test_agent_definition_defaults():
    """NodeAgentDefinition has correct defaults"""
    d = NodeAgentDefinition(
        node_type_name="IntakePump",
        agent_md_content="# Agent: IntakePump",
    )
    assert d.agent_enabled is True
    assert d.agent_runtime_config == {}
    assert d.data_source is None


def test_agent_run_state_defaults():
    """AgentRunState initializes with IDLE status"""
    s = AgentRunState(node_type_name="TestNode")
    assert s.status == AgentRunStatus.IDLE
    assert s.run_count == 0
    assert s.logs == []
    assert s.feedback_queue == []


def test_feedback_item_creation():
    """FeedbackItem auto-generates id and timestamp"""
    fb = FeedbackItem(content="Please check turbidity threshold")
    assert fb.id.startswith("fb_")
    assert fb.applied is False
    assert "turbidity" in fb.content


def test_agent_log_creation():
    """AgentRunLog creates with defaults"""
    log = AgentRunLog(message="Test log")
    assert log.level == "info"
    assert log.timestamp  # auto-generated
    assert log.data is None


def test_agent_state_transitions():
    """AgentRunState can transition between statuses"""
    s = AgentRunState(node_type_name="TestNode")
    assert s.status == AgentRunStatus.IDLE

    s.status = AgentRunStatus.RUNNING
    assert s.status == AgentRunStatus.RUNNING

    s.status = AgentRunStatus.PAUSED
    assert s.status == AgentRunStatus.PAUSED

    s.status = AgentRunStatus.IDLE
    assert s.status == AgentRunStatus.IDLE
