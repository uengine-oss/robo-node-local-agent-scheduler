# Node-Local Agent Scheduler

Polls Neo4j ontology node types that have `Agents.md` definitions and executes them as DeepAgent subprocesses.

## Quick Start

```bash
cd node-local-agent-scheduler
pip install -e .
python -m app.main
# → http://localhost:8091
```

## Neo4j Property Contract

The scheduler looks for these properties on `:Table:ObjectType` nodes:

| Property | Type | Description |
|----------|------|-------------|
| `agentMdContent` | string | Full Agents.md content (markdown with @mentions) |
| `agentEnabled` | boolean | Whether the agent is active (default: true) |
| `agentRuntimeConfig` | JSON string | Optional runtime parameters |
| `agentLastStatus` | string | Last execution status (set by scheduler) |
| `agentLastRunAt` | datetime | Last execution timestamp (set by scheduler) |
| `agentLastError` | string | Last error message if failed (set by scheduler) |

## @mention Syntax

Use these references in `Agents.md` to link to node metadata:

| Syntax | Resolves To | Example |
|--------|------------|---------|
| `@field:name` | Data source column | `@field:turbidity` |
| `@method:name` | Linked Behavior/Method node | `@method:calculateAging` |
| `@node:name` | Connected ontology object | `@node:IntakePump` |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/agents` | List all discovered agent states |
| `GET` | `/agents/{nodeType}` | Get specific agent state |
| `POST` | `/agents/{nodeType}/run` | Manually trigger a run |
| `POST` | `/agents/{nodeType}/control` | Stop/pause/resume (`{"action": "..."}`) |
| `POST` | `/agents/{nodeType}/feedback` | Queue feedback for next cycle |
| `GET` | `/agents/{nodeType}/logs` | Get recent logs |
| `GET` | `/agents/{nodeType}/logs/stream` | SSE log stream |
| `GET` | `/status` | Scheduler overview |
| `GET` | `/health` | Health check |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j connection |
| `NEO4J_USER` | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | `12345analyzer` | Neo4j password |
| `OPENAI_API_KEY` | *(required)* | OpenAI API key for LLM execution |
| `DOMAIN_LAYER_URL` | `http://localhost:8002` | Domain layer service URL |
| `POLL_INTERVAL_SECONDS` | `30` | Seconds between discovery cycles |
| `MAX_CONCURRENT_AGENTS` | `5` | Max parallel agent runs |
| `AGENT_EXECUTION_TIMEOUT_SECONDS` | `300` | Per-agent run timeout |
| `API_PORT` | `8091` | Service port |

## Architecture

```
node-local-agent-scheduler/
├── app/
│   ├── main.py              # FastAPI application
│   ├── config.py             # Settings
│   ├── models/
│   │   └── agent.py          # Data models
│   ├── routers/
│   │   └── agents.py         # REST + SSE endpoints
│   ├── services/
│   │   ├── neo4j_registry.py # Neo4j agent discovery
│   │   ├── agent_runner.py   # Subprocess execution engine
│   │   └── scheduler.py      # Polling loop
│   └── runner/
│       └── run_deepagent.py  # Subprocess entry point
├── tests/
├── Dockerfile
└── pyproject.toml
```
