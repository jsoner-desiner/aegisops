# AegisOps 系统架构设计文档

> 版本: v1.0  
> 日期: 2026-06-25  
> 架构风格: Microservices + Event-Driven + Multi-Agent

---

## 1. C4 模型

### 1.1 系统上下文图（Context）

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              AegisOps 系统                                   │
│                                                                             │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐  │
│  │  监控平台    │    │  运维工程师  │    │  研发团队   │    │  安全合规   │  │
│  │ DataWorks   │◄──►│    (人)     │◄──►│   负责人    │◄──►│   负责人    │  │
│  │ Prometheus  │    │             │    │             │    │             │  │
│  │ Airflow     │    │             │    │             │    │             │  │
│  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘    └──────┬──────┘  │
│         │                  │                  │                  │         │
│         │ 告警事件          │ 诊断报告          │ 运维大盘          │ 审计报表  │
│         │ 指标数据          │ 交互确认          │ 规则管理          │ 合规检查  │
│         ▼                  ▼                  ▼                  ▼         │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                     AegisOps 智能运维平台                            │   │
│  │  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐  │   │
│  │  │Multi-Agent│  │ 分级决策 │  │ 动作执行 │  │ 规则进化 │  │ 安全治理 │  │   │
│  │  │ 诊断引擎  │  │  引擎   │  │  层     │  │  引擎   │  │  框架   │  │   │
│  │  └─────────┘  └─────────┘  └─────────┘  └─────────┘  └─────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│         │                                                                   │
│         │ 通知                                                              │
│         ▼                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  钉钉 │ 飞书 │ 企微 │ Slack │ Telegram │ GitLab │ 邮件               │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1.2 容器图（Container）

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           AegisOps 容器架构                                  │
│                                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│  │   前端应用    │  │   中转服务    │  │  Agent 引擎   │  │  可观测性    │    │
│  │  React SPA   │  │   FastAPI    │  │  Hermes +    │  │  OTel +     │    │
│  │  Ant Design  │  │  WebSocket   │  │  LangGraph   │  │  Jaeger     │    │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘    │
│         │                 │                 │                 │            │
│         │                 │                 │                 │            │
│  ┌──────┴───────┐  ┌──────┴───────┐  ┌──────┴───────┐  ┌──────┴───────┐    │
│  │  PostgreSQL  │  │    Redis     │  │    Kafka     │  │  Prometheus  │    │
│  │  (关系数据)   │  │   (缓存)     │  │  (事件总线)   │  │   (指标)     │    │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘    │
│                                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                      │
│  │    Milvus    │  │    Neo4j     │  │ GreptimeDB   │                      │
│  │  (向量检索)   │  │  (图数据库)   │  │  (时序数据)   │                      │
│  └──────────────┘  └──────────────┘  └──────────────┘                      │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1.3 组件图（Component）—— Multi-Agent 诊断引擎

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        Multi-Agent 诊断引擎                                  │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                      Orchestrator（调度编排器）                       │   │
│  │         拆解故障 → 调度专精 Agent → 聚合结果 → 输出诊断报告            │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│         │              │              │              │              │        │
│         ▼              ▼              ▼              ▼              ▼        │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐  │
│  │ 监控Agent │   │ 日志Agent │   │ 指标Agent │   │ 决策Agent │   │ 审计Agent │  │
│  │──────────│   │──────────│   │──────────│   │──────────│   │──────────│  │
│  │告警降噪  │   │日志解析  │   │时序检测  │   │根因推理  │   │合规校验  │  │
│  │值班路由  │   │错误分类  │   │容量分析  │   │策略生成  │   │事后复盘  │  │
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘   └──────────┘  │
│                                                                             │
│  通信机制：Kafka 事件流 + 共享状态（Redis）+ 超时/断路器约束                   │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. 核心数据流

### 2.1 端到端故障处理流

```
┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐
│ 监控采集 │───►│ 中转服务 │───►│ Agent诊断 │───►│ 分级决策 │───►│ 动作执行 │───►│ 结果通知 │
│ (轮询)  │    │ (Flask) │    │ (Skill)  │    │ (引擎)   │    │ (脚本)   │    │ (钉钉)  │
└─────────┘    └─────────┘    └─────────┘    └─────────┘    └─────────┘    └─────────┘
                                                                  │
                                                                  ▼
                                                           ┌─────────┐
                                                           │ 案例沉淀 │
                                                           │ 规则进化 │
                                                           └─────────┘
```

### 2.2 诊断引擎内部流程

```
告警输入
    │
    ▼
┌─────────────────┐
│ 1. 实例信息采集  │──► DataWorks / 调度平台 OpenAPI
└────────┬────────┘
         ▼
┌─────────────────┐
│ 2. 日志智能解析  │──► SQL / Cupid / Mixed 分类器
└────────┬────────┘
         ▼
┌─────────────────┐
│ 3. 深层错误获取  │──► ODPS / 计算引擎 REST API
└────────┬────────┘
         ▼
┌─────────────────┐
│ 4. 关联分析     │──► 代码变更 + 运维操作 + 上游依赖
└────────┬────────┘
         ▼
┌─────────────────┐
│ 5. 调度链路追溯  │──► 外层周期实例 → 根工作流 → 当前实例
└────────┬────────┘
         ▼
┌─────────────────┐
│ 6. 知识库检索   │──► Milvus 向量检索 + Neo4j 图遍历
└────────┬────────┘
         ▼
┌──────────────────────────────────────────┐
│ 输出：诊断报告（Markdown）+ 诊断结论（JSON）│
└──────────────────────────────────────────┘
```

### 2.3 分级决策引擎流程

```
诊断结论（JSON）
      │
      ▼
┌──────────────────────────────────────────────────────────┐
│ ① 规则匹配（三级降级）                                    │
│    第一级：error_pattern 精确匹配                          │
│    第二级：error_category 类目匹配                        │
│    第三级：_default.yaml 全局兜底                         │
└────────────────────────┬─────────────────────────────────┘
                         ▼
┌──────────────────────────────────────────────────────────┐
│ ② 案例库查询 + 置信度调整                                 │
│    查询全局聚合统计 → 历史成功率高则上调 / 低则下调        │
└────────────────────────┬─────────────────────────────────┘
                         ▼
┌──────────────────────────────────────────────────────────┐
│ ③ 决策树评估                                              │
│    检查阈值条件 + 上下文条件 + 修复建议条件                 │
│    首个满足的分支即为最终决策                              │
└────────────────────────┬─────────────────────────────────┘
                         ▼
┌──────────────────────────────────────────────────────────┐
│ 输出：动作（rerun / rerun_with_approval / fix_code        │
│       / investigate / escalate）+ 参数 + 置信度           │
└──────────────────────────────────────────────────────────┘
```

---

## 3. 数据模型设计

### 3.1 核心实体关系

```
┌─────────────┐       ┌─────────────┐       ┌─────────────┐
│   Alert     │──────►│  Diagnosis  │──────►│  Decision   │
│   (告警)     │ 1:1   │   (诊断)     │ 1:1   │   (决策)     │
└─────────────┘       └─────────────┘       └─────────────┘
      │                     │                     │
      │                     │                     │
      ▼                     ▼                     ▼
┌─────────────┐       ┌─────────────┐       ┌─────────────┐
│  Instance   │       │  DiagReport │       │   Action    │
│  (实例信息)  │       │ (诊断报告)   │       │   (动作)     │
└─────────────┘       └─────────────┘       └─────────────┘
                                                   │
                                                   ▼
                                            ┌─────────────┐
                                            │   Case      │
                                            │  (案例库)    │
                                            └─────────────┘

┌─────────────┐       ┌─────────────┐       ┌─────────────┐
│    Rule     │◄─────►│  RuleSet    │       │  Knowledge  │
│   (规则)     │  n:1  │  (规则集)    │       │   (知识库)   │
└─────────────┘       └─────────────┘       └─────────────┘
```

### 3.2 关键表结构（PostgreSQL）

```sql
-- 告警表
CREATE TABLE alerts (
    id BIGSERIAL PRIMARY KEY,
    alert_id VARCHAR(64) UNIQUE NOT NULL,
    source VARCHAR(32) NOT NULL,           -- dataworks, airflow, prometheus...
    instance_id VARCHAR(128) NOT NULL,
    project_space VARCHAR(64),
    severity VARCHAR(16) NOT NULL,         -- P0, P1, P2, P3
    status VARCHAR(16) DEFAULT 'open',     -- open, diagnosing, resolved, escalated
    raw_payload JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

-- 诊断记录表
CREATE TABLE diagnoses (
    id BIGSERIAL PRIMARY KEY,
    alert_id BIGINT REFERENCES alerts(id),
    error_pattern VARCHAR(64),             -- 错误模式标识符
    error_category VARCHAR(64),            -- 错误大类
    confidence DECIMAL(3,2),               -- 0.00 ~ 1.00
    severity VARCHAR(16),
    root_cause_summary TEXT,
    evidence JSONB,                        -- 支撑证据列表
    context JSONB,                         -- 环境上下文
    report_markdown TEXT,                  -- 给人看的报告
    conclusion_json JSONB,                 -- 给机器用的结论
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 决策记录表
CREATE TABLE decisions (
    id BIGSERIAL PRIMARY KEY,
    diagnosis_id BIGINT REFERENCES diagnoses(id),
    action VARCHAR(32) NOT NULL,           -- rerun, rerun_with_approval, fix_code, investigate, escalate
    parameters JSONB,
    adjusted_confidence DECIMAL(3,2),
    matched_rule VARCHAR(64),
    rule_level INT,                        -- 1, 2, 3
    executed_at TIMESTAMPTZ,
    executed_by VARCHAR(64),               -- agent / user:花名
    result VARCHAR(16),                    -- success, failed, cancelled, pending
    result_detail JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 案例库表
CREATE TABLE case_library (
    id BIGSERIAL PRIMARY KEY,
    error_pattern VARCHAR(64) NOT NULL,
    error_category VARCHAR(64),
    diagnosis_id BIGINT REFERENCES diagnoses(id),
    decision_id BIGINT REFERENCES decisions(id),
    resolution JSONB,                      -- 解决路径：重跑次数、触发方式、是否有代码部署
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 规则表
CREATE TABLE rules (
    id BIGSERIAL PRIMARY KEY,
    rule_id VARCHAR(64) UNIQUE NOT NULL,
    name VARCHAR(128) NOT NULL,
    error_pattern VARCHAR(64),
    error_category VARCHAR(64),
    rule_yaml TEXT NOT NULL,
    version INT DEFAULT 1,
    is_safe_to_rerun BOOLEAN DEFAULT FALSE,
    min_confidence DECIMAL(3,2) DEFAULT 0.7,
    status VARCHAR(16) DEFAULT 'active',   -- active, deprecated, draft
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 审计日志表
CREATE TABLE audit_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_type VARCHAR(16) NOT NULL,       -- agent, user
    actor_id VARCHAR(64) NOT NULL,
    action VARCHAR(64) NOT NULL,
    resource_type VARCHAR(32),
    resource_id VARCHAR(128),
    details JSONB,
    ip_address INET,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 4. 接口设计概述

### 4.1 中转服务 API（FastAPI）

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| POST | `/api/v1/alerts` | 接收外部告警推送 |
| GET | `/api/v1/alerts/{id}` | 查询告警详情 |
| GET | `/api/v1/alerts` | 告警列表查询（分页 + 筛选） |
| GET | `/api/v1/diagnoses/{id}` | 查询诊断详情 |
| GET | `/api/v1/diagnoses/{id}/report` | 获取诊断报告（Markdown） |
| POST | `/api/v1/decisions/{id}/approve` | 人工确认决策 |
| POST | `/api/v1/decisions/{id}/execute` | 手动触发动作执行 |
| GET | `/api/v1/cases` | 案例库查询（分页 + 筛选） |
| GET | `/api/v1/rules` | 规则库列表 |
| POST | `/api/v1/rules` | 创建新规则 |
| PUT | `/api/v1/rules/{id}` | 更新规则 |
| GET | `/api/v1/audit-logs` | 审计日志查询 |
| GET | `/api/v1/dashboard/metrics` | 运维大盘指标 |
| WS | `/ws/v1/alerts` | WebSocket 实时告警推送 |

### 4.2 Agent 内部事件（Kafka Topic）

| Topic | 生产者 | 消费者 | 说明 |
| :--- | :--- | :--- | :--- |
| `alerts.raw` | 监控脚本 | 中转服务 | 原始告警事件 |
| `alerts.processed` | 中转服务 | Orchestrator | 格式化后的告警 |
| `diagnosis.request` | Orchestrator | 诊断 Agent | 触发诊断任务 |
| `diagnosis.completed` | 诊断 Agent | 决策引擎 | 诊断完成事件 |
| `decision.made` | 决策引擎 | 执行层 | 决策结果事件 |
| `action.executed` | 执行层 | 通知网关 + 案例库 | 动作执行结果 |
| `rule.evolution` | 规则进化引擎 | 规则库 | 规则变更事件 |
| `audit.event` | 所有模块 | 审计服务 | 审计事件 |

---

## 5. 部署架构

### 5.1 开发环境

```
┌─────────────────────────────────────────┐
│          Docker Compose                  │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐ │
│  │  backend │  │ frontend│  │  redis  │ │
│  │ FastAPI  │  │  React  │  │         │ │
│  └─────────┘  └─────────┘  └─────────┘ │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐ │
│  │postgres │  │  kafka  │  │ milvus  │ │
│  └─────────┘  └─────────┘  └─────────┘ │
└─────────────────────────────────────────┘
```

### 5.2 生产环境（K8s）

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         Kubernetes Cluster                                   │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                          Ingress (Nginx)                             │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│         │                              │                                    │
│         ▼                              ▼                                    │
│  ┌─────────────┐              ┌─────────────┐                              │
│  │  frontend   │              │   gateway   │                              │
│  │  (3 pods)   │              │  (3 pods)   │                              │
│  └─────────────┘              └──────┬──────┘                              │
│                                      │                                      │
│         ┌────────────────────────────┼────────────────────────────┐        │
│         ▼                            ▼                            ▼        │
│  ┌─────────────┐              ┌─────────────┐              ┌─────────────┐  │
│  │   agents    │              │  diagnosis  │              │  decision   │  │
│  │  (2 pods)   │              │  (2 pods)   │              │  (2 pods)   │  │
│  └─────────────┘              └─────────────┘              └─────────────┘  │
│                                                                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐       │
│  │  PostgreSQL │  │    Redis    │  │    Kafka    │  │    Milvus   │       │
│  │  (HA: 3)    │  │  (Sentinel) │  │  (3 brokers)│  │  (2 nodes)  │       │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘       │
│                                                                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                        │
│  │    Neo4j    │  │ GreptimeDB  │  │  Prometheus │                        │
│  │  (Cluster)  │  │  (2 nodes)  │  │  + Grafana  │                        │
│  └─────────────┘  └─────────────┘  └─────────────┘                        │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 6. 关键技术决策记录（ADR）

### ADR-001：为什么选 Hermes Agent 而非自研 Agent 框架？

- **决策**：使用 Hermes Agent 作为 Agent 引擎底座
- **理由**：开源、有记忆闭环、技能生态兼容 agentskills.io、多平台网关原生支持、部署灵活
- **风险**：与阿里内部 Devix 的 Agent 能力有差异，需预留适配层
- **替代方案**：自研 Agent 框架（成本过高，维护负担重）

### ADR-002：为什么用 LangGraph 做 Multi-Agent 编排？

- **决策**：LangGraph 负责 Agent 状态机编排，自定义 Orchestrator 负责高层调度
- **理由**：LangGraph 提供成熟的循环、分支、等待人审等状态机原语；自定义 Orchestrator 保留业务灵活性
- **风险**：LangGraph 学习曲线较陡
- **替代方案**：纯自研状态机（开发周期长）、CrewAI（生态较新，稳定性待验证）

### ADR-003：为什么规则引擎自研而非使用 Drools？

- **决策**：自研轻量级 YAML 规则 + Python 决策树
- **理由**：规则结构简单（三级匹配 + 决策树），Drools 过于重量级；YAML 便于版本管理和人工编辑
- **风险**：复杂规则场景可能需要增强
- **替代方案**：Drools（过重）、JSON Rules Engine（功能有限）

---

## 7. 安全设计要点

1. **网络隔离**：生产环境 Agent 执行节点部署在独立 VPC/Namespace
2. **密钥管理**：所有 API Key、SSH Key 存储在 Vault（HashiCorp Vault / 阿里云 KMS），Agent 运行时动态获取临时凭证
3. **代码修复流程**：Agent 生成修复提案 → 创建 PR → 人工 Code Review → 合并 → 自动部署
4. **数据脱敏**：日志和诊断报告中自动脱敏敏感信息（密码、Token、手机号）
5. **限流熔断**：中转服务对单个实例的 API 调用限流，防止 Agent 死循环导致 API 风暴

---

> **关联文档：** [PRD.md](./PRD.md) | [API_SPEC.md](./API_SPEC.md)
