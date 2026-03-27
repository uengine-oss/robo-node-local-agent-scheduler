#!/usr/bin/env python3
"""
Subprocess entry-point for running a single DeepAgent.

Environment variables consumed:
  AGENT_MD_PATH       - path to the Agents.md temp file
  NODE_TYPE_NAME      - the ontology node type name
  OPENAI_API_KEY      - LLM key
  NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD
  DOMAIN_LAYER_URL    - domain-layer base URL for context queries
  DATA_SOURCE         - optional data source name
  DATA_SOURCE_SCHEMA  - optional data source schema
  AGENT_RUNTIME_CONFIG - optional JSON string of runtime config
"""
import json
import os
import re
import sys
import traceback
import urllib.request
import urllib.parse


# ============================================================================
# Built-in Tools — callable by the LLM agent
# ============================================================================

DOMAIN_URL = os.environ.get("DOMAIN_LAYER_URL", "http://localhost:8002")
NODE_TYPE = os.environ.get("NODE_TYPE_NAME", "unknown")


def _api_post(path: str, body: dict) -> dict:
    """Helper: POST JSON to domain-layer API"""
    url = f"{DOMAIN_URL}{path}"
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        print(f"[{NODE_TYPE}] API call failed: {url} — {e}")
        return {"error": str(e)}


def _api_get(path: str) -> dict:
    """Helper: GET from domain-layer API"""
    url = f"{DOMAIN_URL}{path}"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        print(f"[{NODE_TYPE}] API call failed: {url} — {e}")
        return {"error": str(e)}


# --- visualization.* ---

def visualization_setBadge(text: str = "⚠️", color: str = "#facc15") -> str:
    """노드에 배지(텍스트/이모지)를 표시한다."""
    encoded = urllib.parse.quote(NODE_TYPE, safe="")
    result = _api_post(f"/ontology/object-types/{encoded}/visual-effects", {
        "effect": "setBadge",
        "value": {"text": text, "color": color}
    })
    return json.dumps(result, ensure_ascii=False)


def visualization_removeBadge() -> str:
    """노드의 배지를 제거한다."""
    encoded = urllib.parse.quote(NODE_TYPE, safe="")
    result = _api_post(f"/ontology/object-types/{encoded}/visual-effects", {
        "effect": "removeBadge"
    })
    return json.dumps(result, ensure_ascii=False)


def visualization_setColor(color: str) -> str:
    """노드의 배경색을 변경한다. (예: '#ef4444')"""
    encoded = urllib.parse.quote(NODE_TYPE, safe="")
    result = _api_post(f"/ontology/object-types/{encoded}/visual-effects", {
        "effect": "setColor", "value": color
    })
    return json.dumps(result, ensure_ascii=False)


def visualization_setAlert(enabled: bool = True) -> str:
    """노드에 경고 깜빡임 효과를 적용/해제한다."""
    encoded = urllib.parse.quote(NODE_TYPE, safe="")
    effect = "setAlert" if enabled else "clearAlert"
    result = _api_post(f"/ontology/object-types/{encoded}/visual-effects", {
        "effect": effect
    })
    return json.dumps(result, ensure_ascii=False)


def visualization_setTooltip(text: str) -> str:
    """노드의 호버 툴팁 텍스트를 설정한다."""
    encoded = urllib.parse.quote(NODE_TYPE, safe="")
    result = _api_post(f"/ontology/object-types/{encoded}/visual-effects", {
        "effect": "setTooltip", "value": text
    })
    return json.dumps(result, ensure_ascii=False)


# --- notification.* ---

def notification_log(message: str) -> str:
    """에이전트 로그에 메시지를 기록한다."""
    print(f"[{NODE_TYPE}] LOG: {message}")
    return json.dumps({"logged": True, "message": message})


def notification_send(message: str) -> str:
    """알림 메시지를 전송한다. (현재는 로그 + 배지로 표현)"""
    print(f"[{NODE_TYPE}] NOTIFICATION: {message}")
    visualization_setBadge("🔔", "#3b82f6")
    return json.dumps({"sent": True, "message": message})


# --- data.* ---

def data_query(sql: str) -> str:
    """연결된 데이터소스에서 SQL을 실행하고 결과를 반환한다."""
    # This calls text2sql or domain-layer for execution
    result = _api_post(f"/ontology/object-types/{urllib.parse.quote(NODE_TYPE, safe='')}/execute-query", {
        "sql": sql
    })
    return json.dumps(result, ensure_ascii=False)


def data_getLatest(limit: int = 5) -> str:
    """연결된 데이터소스에서 최신 데이터를 조회한다."""
    encoded = urllib.parse.quote(NODE_TYPE, safe="")
    result = _api_get(f"/ontology/object-types/{encoded}/data?limit={limit}")
    return json.dumps(result, ensure_ascii=False)


# --- process.* (ProcessGPT) ---

AGENT_SCHEDULER_URL = os.environ.get("AGENT_SCHEDULER_URL", "http://localhost:8089")


def _agent_sched_post(path: str, body: dict) -> dict:
    """Helper: POST JSON to agent-scheduler API"""
    url = f"{AGENT_SCHEDULER_URL}{path}"
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        print(f"[{NODE_TYPE}] Agent-scheduler API call failed: {url} — {e}")
        return {"error": str(e)}


def process_execute(process_name: str, form_values: str = "{}") -> str:
    """ProcessGPT 프로세스를 실행한다. form_values는 JSON 문자열로 전달."""
    try:
        fv = json.loads(form_values) if isinstance(form_values, str) else form_values
    except json.JSONDecodeError:
        fv = {}

    print(f"[{NODE_TYPE}] Executing ProcessGPT process: {process_name}")
    result = _agent_sched_post("/profiles/processgpt/execute", {
        "process_name": process_name,
        "form_values": fv,
        "dry_run": False,
    })
    return json.dumps(result, ensure_ascii=False)


def process_list() -> str:
    """사용 가능한 ProcessGPT 프로세스 목록을 조회한다."""
    url = f"{AGENT_SCHEDULER_URL}/profiles/processgpt/processes"
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            return resp.read().decode()
    except Exception as e:
        return json.dumps({"error": str(e)})


# Tool registry for LangChain
BUILTIN_TOOLS = {
    "visualization.setBadge": visualization_setBadge,
    "visualization.removeBadge": visualization_removeBadge,
    "visualization.setColor": visualization_setColor,
    "visualization.setAlert": visualization_setAlert,
    "visualization.setTooltip": visualization_setTooltip,
    "notification.log": notification_log,
    "notification.send": notification_send,
    "process.execute": process_execute,
    "process.list": process_list,
    "data.query": data_query,
    "data.getLatest": data_getLatest,
}


# ============================================================================
# Main
# ============================================================================

def main():
    agent_md_path = os.environ.get("AGENT_MD_PATH")

    if not agent_md_path or not os.path.exists(agent_md_path):
        print(f"[{NODE_TYPE}] ERROR: AGENT_MD_PATH not set or file missing")
        sys.exit(1)

    with open(agent_md_path, "r", encoding="utf-8") as f:
        agent_md = f.read()

    print(f"[{NODE_TYPE}] Agent.md loaded ({len(agent_md)} chars)")

    # Parse @mention references
    mentions = _extract_mentions(agent_md)
    if mentions:
        print(f"[{NODE_TYPE}] Resolved mentions: {mentions}")

    try:
        from langchain_openai import ChatOpenAI
        from langchain_core.tools import tool as lc_tool
        from langchain_core.messages import SystemMessage, HumanMessage
        from langgraph.prebuilt import create_react_agent

        print(f"[{NODE_TYPE}] Using LangGraph ReAct agent with {len(BUILTIN_TOOLS)} built-in tools")

        llm = ChatOpenAI(
            model=os.environ.get("OPENAI_LLM_MODEL", "gpt-4o-mini"),
            api_key=os.environ.get("OPENAI_API_KEY", ""),
        )

        # Wrap built-in tools as LangChain tools
        lc_tools = []
        for tool_name, tool_fn in BUILTIN_TOOLS.items():
            wrapped = lc_tool(tool_fn)
            wrapped.name = tool_name
            lc_tools.append(wrapped)

        # Create ReAct agent
        agent = create_react_agent(llm, lc_tools)

        system_prompt = (
            f"당신은 '{NODE_TYPE}' 노드 타입의 자율 에이전트입니다.\n"
            f"아래 Agent.md 지시사항에 따라 행동하세요.\n"
            f"사용 가능한 도구(메서드)를 활용하여 조건 판단과 조치를 실행하세요.\n"
            f"한국어로 응답하세요.\n\n"
            f"중요: 조건이 충족되면 반드시 해당 도구를 호출하세요."
        )

        result = agent.invoke({
            "messages": [
                SystemMessage(content=system_prompt),
                HumanMessage(content=agent_md),
            ]
        })

        # Print final response
        for msg in result.get("messages", []):
            if hasattr(msg, 'content') and msg.content:
                role = getattr(msg, 'type', 'unknown')
                if role == 'ai':
                    print(f"[{NODE_TYPE}] Agent: {msg.content}")
                elif role == 'tool':
                    print(f"[{NODE_TYPE}] Tool result: {msg.content[:200]}")

        print(f"[{NODE_TYPE}] Run completed successfully")

    except ImportError as e:
        print(f"[{NODE_TYPE}] WARN: LangGraph not available ({e}), using simple mode")
        _run_simple_mode(agent_md)

    except Exception as e:
        print(f"[{NODE_TYPE}] ERROR: {e}")
        traceback.print_exc()
        sys.exit(1)


def _run_simple_mode(agent_md: str):
    """Fallback: parse Agent.md and execute rules directly"""
    print(f"[{NODE_TYPE}] Simple execution mode")

    # Look for simple IF-THEN rules in the markdown
    rules = re.findall(
        r'@field:(\w+)\s+(?:값이|가)\s*(\d+)\s*(?:이상|초과).*?(?:배지|알림|알럿)',
        agent_md
    )

    if rules:
        print(f"[{NODE_TYPE}] Found {len(rules)} rules to evaluate")
        for field_name, threshold in rules:
            print(f"[{NODE_TYPE}] Rule: IF @field:{field_name} >= {threshold}")
            # In simple mode, just set a badge as indicator
            visualization_setBadge(f"⚠️ {field_name}≥{threshold}", "#ef4444")
    else:
        print(f"[{NODE_TYPE}] No executable rules found in simple mode")
        for line in agent_md.split("\n")[:15]:
            print(f"  {line}")

    print(f"[{NODE_TYPE}] Simple execution completed")


def _extract_mentions(md_content: str) -> dict:
    """Extract @field:, @method:, @node: mentions from markdown"""
    mentions = {"fields": [], "methods": [], "nodes": []}
    for match in re.finditer(r"@field:(\w+)", md_content):
        mentions["fields"].append(match.group(1))
    for match in re.finditer(r"@method:([\w.]+)", md_content):
        mentions["methods"].append(match.group(1))
    for match in re.finditer(r"@node:(\w+)", md_content):
        mentions["nodes"].append(match.group(1))
    return {k: v for k, v in mentions.items() if v}


if __name__ == "__main__":
    main()
