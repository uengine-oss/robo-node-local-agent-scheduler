"""
Tests for @mention parsing in the DeepAgent runner
"""
import sys
import os

# Add the runner module to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app', 'runner'))

from run_deepagent import _extract_mentions


def test_extract_field_mentions():
    md = "Check @field:turbidity and @field:flow_rate values"
    result = _extract_mentions(md)
    assert "fields" in result
    assert "turbidity" in result["fields"]
    assert "flow_rate" in result["fields"]


def test_extract_method_mentions():
    md = "Call @method:calculateAging to determine equipment age"
    result = _extract_mentions(md)
    assert "methods" in result
    assert "calculateAging" in result["methods"]


def test_extract_node_mentions():
    md = "Report to @node:WaterTreatmentPlant and check @node:IntakePump"
    result = _extract_mentions(md)
    assert "nodes" in result
    assert "WaterTreatmentPlant" in result["nodes"]
    assert "IntakePump" in result["nodes"]


def test_extract_mixed_mentions():
    md = """
    ## Decision Rules
    - IF @field:turbidity > 3.0 THEN call @method:alertOperator
    - Check @node:IntakePump status
    """
    result = _extract_mentions(md)
    assert "turbidity" in result.get("fields", [])
    assert "alertOperator" in result.get("methods", [])
    assert "IntakePump" in result.get("nodes", [])


def test_extract_dotted_method_mentions():
    md = "Call @method:visualization.setBadge and @method:process.execute for action"
    result = _extract_mentions(md)
    assert "methods" in result
    assert "visualization.setBadge" in result["methods"]
    assert "process.execute" in result["methods"]


def test_extract_no_mentions():
    md = "This is plain text without any mentions"
    result = _extract_mentions(md)
    assert result == {}  # Empty dict since no categories have items


def test_extract_empty_string():
    result = _extract_mentions("")
    assert result == {}
