# AegisOps - 7x24 AIOps Platform

> Agent-driven automated operations platform built on Harness Engineering principles. Multi-Agent collaboration for intelligent fault diagnosis, decision-making, and recovery.

## Core Features

- **Multi-Agent Collaborative Diagnosis** - 5 specialized agents (Monitor, Log, Metric, Decision, Audit) orchestrated via a shared context pipeline
- **Three-Level Rule Matching** - Exact pattern match -> Category match -> Global default fallback, ensuring accurate decisions
- **Progressive Trust** - Dynamic confidence adjustment based on historical success rates; new faults handled conservatively, familiar faults progressively automated
- **Three Safety Lines** - Auto-rerun constraints, code fix triple protection, unknown fault escalation to humans
- **Rule Self-Evolution** - Three parallel paths: new rule discovery, rule effectiveness review, auto-rerun safety audit downgrade
- **Predictive Operations** - Linear regression capacity forecasting + rolling statistics anomaly detection for proactive failure prevention
- **Full Observability** - OpenTelemetry distributed tracing (GenAI semantic conventions), Prometheus business metrics, structured logging

## Architecture

```
                    +-----------+
    [Monitoring] ->|  Monitor   |---+
                    |  Agent    |   |
                    +-----------+   |
                    +-----------+   |
                    |  Log      |---+
    [Alert Ingest] ->|  Agent    |   |    +-------------+    +-----------+    +---------+
                    +-----------+   | -> |  Orchestrator| -> |  Decision | -> |Execution|
                    +-----------+   |    |  (Pipeline)  |    |  Engine   |    |  Layer  |
                    |  Metric   |---+    +-------------+    +-----------+    +---------+
                    |  Agent    |        OpenTelemetry        |                |
                    +-----------+         Tracing        Rule Match      Rerun
                    +-----------+                          Case Stats     Code Fix
                    |  Decision |                          Confidence     Notify
                    |  Agent    |                          Adjustment
                    +-----------+                                 |
                    +-----------+                                 v
                    |  Audit    |                          +-----------+
                    |  Agent    |                          |Notification|
                    +-----------+                          |  Gateway   |
                                                            +-----------+
                                                              DingTalk
                                                               Email
```

**Data flow**: Alert Ingest -> Multi-Agent Pipeline -> Rule Engine -> Case Library Statistics -> Confidence Adjustment -> Decision Tree -> Execution -> Notification

## Tech Stack

| Layer | Technology |
|---|---|
| Backend Framework | FastAPI + SQLAlchemy 2.0 (async) |
| Database | PostgreSQL 16 + Redis 7 |
| Message Queue | Kafka |
| Vector DB | Milvus |
| Agent Framework | Hermes Agent + LangGraph |
| LLM | DeepSeek / Qwen |
| Frontend | React 18 + Ant Design Pro + Vite 5 |
| Observability | OpenTelemetry + Prometheus + Jaeger |
| Deployment | Docker + Kubernetes + Nginx |

## API Endpoints

### Business Operations (`/api/v1`)

| Method | Path | Description |
|---|---|---|
| POST | `/alerts` | Create a new alert |
| GET | `/alerts` | List alerts (paginated) |
| GET | `/alerts/{alert_id}` | Get alert detail |
| GET | `/diagnoses/{id}` | Get diagnosis result |
| GET | `/diagnoses/{id}/report` | Get diagnosis report (Markdown) |
| POST | `/decisions/{id}/approve` | Approve or reject a decision |
| POST | `/decisions/{id}/execute` | Manually execute a decision |
| GET | `/cases` | List case library |
| GET | `/rules` | List decision rules |
| POST | `/rules` | Create a rule |
| PUT | `/rules/{rule_id}` | Update a rule |
| GET | `/audit-logs` | List audit logs |
| GET | `/dashboard/metrics` | Dashboard statistics |

### Observability (`/api/v1`)

| Method | Path | Description |
|---|---|---|
| GET | `/metrics` | Prometheus scrape endpoint |
| GET | `/health` | Liveness probe (DB + Redis + Kafka) |
| GET | `/ready` | Readiness probe (DB only) |

### Real-time

| Protocol | Path | Description |
|---|---|---|
| WebSocket | `/ws/v1/alerts` | Real-time alert streaming |

## Quick Start

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for detailed deployment instructions.

```bash
# Start infrastructure
docker-compose -f infra/docker/docker-compose.yml up -d

# Start backend
cd backend && uvicorn aegisops.main:app --reload --port 8000

# Start frontend
cd frontend && npm install && npm run dev
```

## Project Structure

```
aegisops/
├── backend/
│   ├── src/aegisops/
│   │   ├── agents/            # Multi-Agent engine (5 agents + orchestrator)
│   │   │   ├── monitor_agent.py    # Alert dedup, suppression, validation
│   │   │   ├── log_agent.py         # Multi-source log fetch + regex + LLM analysis
│   │   │   ├── metric_agent.py      # Time-series anomaly + capacity trend
│   │   │   ├── decision_agent.py    # Root cause analysis + confidence scoring
│   │   │   ├── audit_agent.py       # Sensitive data detection + safety check
│   │   │   ├── orchestrator.py      # Sequential pipeline with circuit-breaker
│   │   │   └── hermes_client.py     # LLM client + Hermes skill invocation
│   │   ├── decision/         # Decision engine
│   │   │   ├── rules.py            # 3-level rule matching engine
│   │   │   ├── case_stats.py       # Case library statistics + Redis cache
│   │   │   ├── confidence.py       # 5-factor confidence adjustment
│   │   │   └── engine.py           # Decision pipeline orchestrator
│   │   ├── execution/        # Execution layer
│   │   │   ├── base.py             # Executor abstract base
│   │   │   ├── rerun_executor.py   # Instance rerun with retry + polling
│   │   │   ├── code_fix_executor.py# Code fix with Agent review (critical)
│   │   │   └── dispatcher.py       # Approval flow + Kafka events
│   │   ├── notification/     # Notification gateway
│   │   │   ├── dingtalk.py         # Webhook (HMAC-SHA256) + card + work notice
│   │   │   ├── email_channel.py    # aiosmtplib async SMTP + HTML template
│   │   │   └── gateway.py           # Route by type + severity
│   │   ├── observability/    # Observability
│   │   │   ├── otel.py             # OTLP + Jaeger exporter init
│   │   │   ├── metrics.py          # Prometheus counters/gauges/histograms
│   │   │   └── tracing.py          # GenAI semantic convention decorators
│   │   ├── predictive/       # Predictive ops
│   │   │   ├── capacity_predictor.py  # Linear regression + 7-day forecast
│   │   │   ├── anomaly_detector.py    # Rolling stats + extrapolation
│   │   │   └── daily_report.py        # Structured Markdown daily report
│   │   ├── gateway/          # REST API + WebSocket
│   │   ├── models/           # ORM models (6 entities)
│   │   ├── adapter/          # Platform adapter (DataWorks)
│   │   ├── monitor/          # Alert collection + cron scheduler
│   │   ├── messaging/        # Kafka producer/consumer (8 topics)
│   │   ├── cache/            # Redis async wrapper with graceful degradation
│   │   └── db/               # SQLAlchemy async session
│   └── tests/
│       ├── unit/             # Rule engine + confidence unit tests (12 cases)
│       └── integration/      # API + execution integration tests
├── frontend/
│   └── src/
│       ├── pages/
│       │   ├── Dashboard/    # Stats + ECharts + latest alerts
│       │   ├── Alerts/       # ProTable + severity filters + JSON preview
│       │   ├── Decisions/    # Approval/reject with Popconfirm
│       │   └── Diagnosis/    # Root cause + evidence + Markdown report
│       ├── components/       # AlertCard, StatCard
│       ├── services/         # Axios API client + WebSocket client
│       ├── layouts/          # ProLayout with WS status indicator
│       └── utils/            # Format helpers (severity, action, status)
├── infra/
│   ├── docker/              # Dockerfile, docker-compose, nginx
│   ├── k8s/                 # Kubernetes manifests (7 files)
│   └── db/migrations/       # Alembic async migrations
├── docs/
│   ├── PRD.md               # Product requirements
│   ├── ARCHITECTURE.md      # C4 architecture design
│   └── DEPLOYMENT.md        # Deployment guide
└── .github/workflows/        # CI/CD pipeline
```

## Development Progress

| Sprint | Phase | Status |
|---|---|---|
| 1 | Requirements & Architecture | Done |
| 2 | Infrastructure & Core Framework | Done |
| 3 | Multi-Agent Engine Core | Done |
| 4 | Decision Engine & Grading | Done |
| 5 | Execution Layer & Notification | Done |
| 6 | Frontend Dashboard | Done |
| 7 | Observability & Predictive Ops | Done |
| 8 | Integration Testing & Deployment | Done |

## Code Stats

- Backend Python: ~8,600 lines (48 modules)
- Frontend TypeScript/TSX: ~1,500 lines (17 components)
- Unit Tests: 12 cases, 100% pass
- Module Coverage: rule engine 88%, confidence 87%

## License

MIT License
