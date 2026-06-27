# AegisOps Deployment Guide

## Requirements

| Component | Minimum Version |
|---|---|
| Docker | >= 24.0 |
| Docker Compose | >= 2.20 |
| Kubernetes | >= 1.28 (optional) |
| Python | >= 3.11 |
| Node.js | >= 18.0 |

## Development Environment

### 1. Start Infrastructure

```bash
git clone <repo-url> && cd aegisops
docker-compose -f infra/docker/docker-compose.yml up -d
```

This starts PostgreSQL, Redis, Kafka, Milvus (standalone), and etcd.

### 2. Install Backend Dependencies

```bash
cd backend
pip install -e ".[dev]"
```

### 3. Database Migration

```bash
cd backend
alembic -c infra/db/migrations/alembic.ini upgrade head
```

### 4. Start Backend

```bash
uvicorn aegisops.main:app --reload --host 0.0.0.0 --port 8000
```

API docs available at `http://localhost:8000/docs` when `DEBUG=true`.

### 5. Start Frontend (new terminal)

```bash
cd frontend
npm install
npm run dev
```

Frontend dev server at `http://localhost:3000`, proxying `/api` to backend on port 8000.

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL async connection string | `postgresql+asyncpg://aegisops:aegisops@localhost:5432/aegisops` |
| `REDIS_URL` | Redis connection string | `redis://localhost:6379/0` |
| `KAFKA_BOOTSTRAP_SERVERS` | Kafka broker address | `localhost:9092` |
| `LLM_API_KEY` | LLM service API key (DeepSeek/Qwen) | (empty) |
| `LLM_MODEL` | Model name for Agent LLM calls | `deepseek-chat` |
| `SECRET_KEY` | JWT signing key | `change-me-in-production` |
| `OTEL_EXPORTER_ENDPOINT` | OpenTelemetry OTLP exporter endpoint | (empty, disables tracing) |
| `JAEGER_ENDPOINT` | Jaeger exporter endpoint | (empty, disables tracing) |
| `DEBUG` | Enable debug mode (docs, CORS, reload) | `false` |
| `LOG_LEVEL` | Logging level | `INFO` |

## Production Deployment

### Docker Compose

```bash
# Build images
docker build -f infra/docker/Dockerfile.backend -t aegisops/backend:latest .
docker build -f infra/docker/Dockerfile.frontend -t aegisops/frontend:latest .

# Start production stack
docker-compose -f infra/docker/docker-compose.prod.yml up -d
```

Production compose includes:
- Nginx reverse proxy (port 80, `/api` -> backend, `/` -> frontend)
- Backend: 3 replicas behind Nginx
- Frontend: static files served by Nginx
- PostgreSQL, Redis, Kafka (KRaft single node), Milvus standalone
- All services with `restart: unless-stopped` and named volumes

### Kubernetes

```bash
# Create namespace
kubectl apply -f infra/k8s/namespace.yaml

# Create ConfigMap
kubectl apply -f infra/k8s/configmap.yaml

# Create Secret (replace values)
kubectl create secret generic aegisops-secrets \
  --from-literal=DATABASE_URL='postgresql+asyncpg://user:pass@postgres-host:5432/aegisops' \
  --from-literal=REDIS_URL='redis://redis-host:6379/0' \
  --from-literal=KAFKA_BOOTSTRAP_SERVERS='kafka:9092' \
  --from-literal=LLM_API_KEY='sk-xxx' \
  --from-literal=SECRET_KEY='your-production-secret' \
  -n aegisops

# Deploy services
kubectl apply -f infra/k8s/backend-deployment.yaml
kubectl apply -f infra/k8s/backend-service.yaml
kubectl apply -f infra/k8s/frontend-deployment.yaml
kubectl apply -f infra/k8s/frontend-service.yaml
kubectl apply -f infra/k8s/ingress.yaml
```

K8s manifests include:
- Backend Deployment: 3 replicas, resources (500m-2 CPU, 512Mi-2Gi RAM), liveness/readiness probes
- Frontend Deployment: 2 replicas, resources (100m-500m CPU, 128Mi-512Mi RAM)
- Ingress: nginx class, host `aegisops.example.com`, `/api` -> backend, `/` -> frontend

## API Verification

After deployment, verify endpoints:

```bash
# Health check (DB + Redis + Kafka)
curl http://localhost:8000/api/v1/health

# Readiness check (DB only)
curl http://localhost:8000/api/v1/ready

# Prometheus metrics
curl http://localhost:8000/api/v1/metrics

# API docs
open http://localhost:8000/docs
```

## Monitoring

| Endpoint | Purpose | Consumer |
|---|---|---|
| `/api/v1/metrics` | Prometheus scrape | Prometheus server |
| `/api/v1/health` | Liveness probe | Kubernetes / Load Balancer |
| `/api/v1/ready` | Readiness probe | Kubernetes |
| `/ws/v1/alerts` | Real-time alerts | Frontend Dashboard |

### Business Metrics (Prometheus)

| Metric | Type | Labels | Description |
|---|---|---|---|
| `aegisops_alerts_received_total` | Counter | source, severity | Total alerts received |
| `aegisops_diagnosis_duration_seconds` | Histogram | - | Diagnosis processing time |
| `aegisops_decision_confidence` | Gauge | - | Latest decision confidence |
| `aegisops_auto_rerun_success_total` | Counter | - | Auto-rerun successes |
| `aegisops_auto_rerun_failure_total` | Counter | - | Auto-rerun failures |
| `aegisops_pending_approvals` | Gauge | - | Current pending approvals |
| `aegisops_case_library_size` | Gauge | - | Total cases in library |
| `aegisops_active_rules` | Gauge | - | Active rule count |

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| Backend crash on startup | Missing `INET` type in old PostgreSQL driver | Ensure `sqlalchemy>=2.0` and use `asyncpg` driver |
| Redis connection refused in tests | Redis not running | Redis graceful degradation returns None, tests pass without Redis |
| WebSocket disconnects | Nginx timeout too short | Increase `proxy_read_timeout` in nginx.conf |
| Kafka consumer lag | Consumer group not started | Check Kafka topics exist and consumer is registered |
| LLM calls failing | Invalid API key or rate limit | Verify `LLM_API_KEY` and check provider quota |
| Decision confidence always low | Case library empty | Populate case library via repeated diagnosis cycles |

## CI/CD

GitHub Actions pipeline (`.github/workflows/ci.yml`) runs on every push:
- Python syntax check (`py_compile`)
- Unit tests (`pytest tests/unit/`)
- Coverage report generation
