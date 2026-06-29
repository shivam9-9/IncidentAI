"""
Recommendation Knowledge Base
──────────────────────────────
Pre-defined 3-tier recommendation sets per failure scenario.

Each entry defines:
  ``immediate``   — actions to take within 30 minutes (stop the bleeding).
  ``short_term``  — actions within 1-2 days (stabilise and prevent recurrence).
  ``long_term``   — architectural improvements over days-weeks.

All recommendations are raw dicts.  The RecommendationEngine instantiates them
as ``Recommendation`` Pydantic objects, computes impact scores, derives
evidence-based rationale, and handles severity escalation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RecommendationSet:
    """Three-tier recommendation bundle for one failure scenario."""
    immediate:  list[dict[str, Any]] = field(default_factory=list)
    short_term: list[dict[str, Any]] = field(default_factory=list)
    long_term:  list[dict[str, Any]] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# Knowledge Base
# ─────────────────────────────────────────────────────────────────────────────

RECOMMENDATION_KB: dict[str, RecommendationSet] = {

    # ── Database connection pool / query exhaustion ───────────────────────────
    "database": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Increase database connection pool size",
                "description": (
                    "The connection pool is exhausted under current load. "
                    "Temporarily increase the maximum pool size to restore service."
                ),
                "action_items": [
                    "Set `spring.datasource.hikari.maximum-pool-size=50` (from default 10)",
                    "Set `spring.datasource.hikari.connection-timeout=30000`",
                    "Restart the application to apply the new pool configuration",
                    "Verify `hikaricp_connections_active` drops after restart",
                ],
                "confidence": 0.93,
                "tags": ["database", "connection-pool", "hikari"],
            },
            {
                "priority": "CRITICAL", "impact": "HIGH",
                "title": "Kill long-running stalled database queries",
                "description": (
                    "Stalled transactions are holding connections, preventing new ones. "
                    "Terminate them to release connections back to the pool."
                ),
                "action_items": [
                    "Run: `SELECT pid, query, now() - query_start AS duration FROM pg_stat_activity WHERE state='active' ORDER BY duration DESC;`",
                    "Terminate stalled queries: `SELECT pg_terminate_backend(pid) WHERE duration > interval '30 seconds';`",
                    "Verify active connection count decreases in `hikaricp_connections_active`",
                ],
                "confidence": 0.89,
                "tags": ["database", "postgres", "immediate"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Add statement-level query timeouts",
                "description": (
                    "Stalled queries held connections indefinitely. "
                    "Enforce statement-level timeouts to bound connection hold time."
                ),
                "action_items": [
                    "Add `spring.jpa.properties.jakarta.persistence.query.timeout=10000`",
                    "Add `SET LOCAL statement_timeout = '10s'` for slow-query candidates",
                    "Enable `pg_stat_statements` extension to identify slow queries continuously",
                    "Set `lock_timeout = '5s'` to prevent lock wait deadlocks",
                ],
                "confidence": 0.88,
                "tags": ["database", "timeout", "postgres"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Add circuit breaker for downstream database-backed APIs",
                "description": (
                    "Slow downstream services caused cascade. "
                    "Add Resilience4j circuit breaker to prevent connection storm propagation."
                ),
                "action_items": [
                    "Add `resilience4j-circuitbreaker` dependency to affected services",
                    "Configure: slidingWindowSize=10, failureRateThreshold=50%, waitDurationInOpenState=30s",
                    "Add fallback response for non-critical DB-backed calls",
                    "Expose circuit breaker state metrics to Prometheus",
                ],
                "confidence": 0.85,
                "tags": ["resilience", "circuit-breaker", "database"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Add connection pool monitoring and pre-exhaustion alerting",
                "description": (
                    "No alert fired before the pool was exhausted. "
                    "Add proactive thresholds to catch pool pressure early."
                ),
                "action_items": [
                    "Alert when `hikaricp_connections_pending > 5` for > 60 s",
                    "Alert when pool utilisation `active / max > 0.80`",
                    "Add Grafana panel: pool active / pending / idle over time",
                    "Add p99 query duration panel to catch slow-query trends",
                ],
                "confidence": 0.91,
                "tags": ["monitoring", "alerting", "database"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Implement read replicas and connection routing",
                "description": (
                    "Offload read queries to replicas to reduce primary connection pressure "
                    "and improve overall throughput capacity."
                ),
                "action_items": [
                    "Provision 1–2 read replicas with streaming replication",
                    "Configure routing: writes → primary, reads → replica (Spring `@Transactional(readOnly=true)`)",
                    "Add replica lag monitoring; alert if lag > 5 s",
                    "Load test the new topology under peak traffic before cutover",
                ],
                "confidence": 0.82,
                "tags": ["database", "architecture", "scaling"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Adopt CQRS pattern to decouple read and write load",
                "description": (
                    "High read load competing with writes amplified pool contention. "
                    "Separating read and write models eliminates this contention class."
                ),
                "action_items": [
                    "Define read models backed by materialised views or an event-sourced read store",
                    "Publish domain events on writes; update read models asynchronously",
                    "Run write path on primary; serve read models from replica or cache",
                    "Measure impact: target < 20% pool utilisation at peak",
                ],
                "confidence": 0.72,
                "tags": ["architecture", "cqrs", "database"],
            },
        ],
    ),

    # ── CPU saturation ────────────────────────────────────────────────────────
    "cpu": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Scale out to additional instances immediately",
                "description": (
                    "CPU is saturated — adding capacity is the fastest way to restore throughput "
                    "while the root cause is investigated."
                ),
                "action_items": [
                    "Scale horizontally: `kubectl scale deployment/<name> --replicas=<current+3>`",
                    "Verify new pods become Ready and traffic is distributed",
                    "Monitor `container_cpu_usage_seconds_total` across all pods",
                    "Update HPA max replicas if scale-out limit was hit",
                ],
                "confidence": 0.92,
                "tags": ["scaling", "kubernetes", "cpu"],
            },
            {
                "priority": "CRITICAL", "impact": "HIGH",
                "title": "Identify and shed the CPU-intensive workload",
                "description": (
                    "A specific operation (endpoint, batch job, or background task) is consuming "
                    "disproportionate CPU. Identify and temporarily disable it."
                ),
                "action_items": [
                    "Run `top -H` or attach async-profiler to identify hot threads",
                    "Check for runaway batch jobs or cron tasks: `kubectl logs <pod> | grep -i scheduled`",
                    "Temporarily disable non-critical background tasks via feature flag",
                    "Add CPU throttle if a specific endpoint is responsible",
                ],
                "confidence": 0.86,
                "tags": ["cpu", "profiling", "immediate"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Add CPU-based autoscaling with sensible thresholds",
                "description": (
                    "The HPA did not scale in time. Tune thresholds and stabilisation windows "
                    "to allow faster scale-out under load spikes."
                ),
                "action_items": [
                    "Set HPA targetCPUUtilizationPercentage=60 (from 80) for earlier scale-out",
                    "Reduce `scaleUp.stabilizationWindowSeconds` to 30 s",
                    "Add custom metric HPA: queue depth or request rate as supplementary triggers",
                    "Load test new thresholds to verify scale-out speed",
                ],
                "confidence": 0.87,
                "tags": ["autoscaling", "kubernetes", "cpu"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Add rate limiting on compute-heavy endpoints",
                "description": (
                    "Unbounded requests to CPU-intensive endpoints allowed load to grow "
                    "without backpressure. Add rate limiting per client."
                ),
                "action_items": [
                    "Add `spring-cloud-gateway` rate limiter or Nginx `limit_req_zone`",
                    "Set limit: 100 rps per client IP / API key for heavy endpoints",
                    "Return 429 Too Many Requests with `Retry-After` header",
                    "Log rejected requests to identify abusive callers",
                ],
                "confidence": 0.84,
                "tags": ["rate-limiting", "resilience", "cpu"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Profile and optimise the CPU-intensive hot path",
                "description": (
                    "Profiling during the incident points to an algorithmic inefficiency. "
                    "Fix the hot path to reduce CPU per request."
                ),
                "action_items": [
                    "Attach async-profiler or YourKit in staging; reproduce the load",
                    "Review algorithms in the identified hot path for O(n²) or regex issues",
                    "Add CPU profiling gate to CI: reject PRs that increase hot-path time > 20%",
                    "Set SLO: p99 CPU per request < 50 ms",
                ],
                "confidence": 0.80,
                "tags": ["performance", "profiling", "cpu"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Move CPU-heavy workloads to a dedicated async worker service",
                "description": (
                    "Co-locating CPU-heavy batch processing with request-serving threads causes "
                    "resource contention. Decouple them via async queues."
                ),
                "action_items": [
                    "Extract CPU-intensive logic into a separate worker service",
                    "Use Kafka/SQS to decouple request handling from processing",
                    "Scale worker service independently; use spot instances for cost efficiency",
                    "Add dead-letter queue for failed tasks",
                ],
                "confidence": 0.85,
                "tags": ["architecture", "async", "cpu"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Implement CPU budget enforcement via cgroups / resource limits",
                "description": (
                    "No hard CPU limits prevented runaway tasks from starving other containers. "
                    "Enforce hard limits and request/limit ratios."
                ),
                "action_items": [
                    "Set Kubernetes `resources.limits.cpu` to 2× `resources.requests.cpu`",
                    "Enable CPU throttling metrics: `container_cpu_cfs_throttled_seconds_total`",
                    "Alert when throttling > 5% of CPU time over 5 min",
                ],
                "confidence": 0.75,
                "tags": ["kubernetes", "resources", "cpu"],
            },
        ],
    ),

    # ── Memory exhaustion / GC pressure ──────────────────────────────────────
    "memory": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Restart the affected instance to recover from heap exhaustion",
                "description": (
                    "The JVM is in GC storm — full GC cycles block all application threads. "
                    "A controlled restart is faster than waiting for recovery."
                ),
                "action_items": [
                    "Capture heap dump before restart: `jcmd <pid> GC.heap_dump /tmp/heap.hprof`",
                    "Perform rolling restart: `kubectl rollout restart deployment/<name>`",
                    "Verify memory drops to baseline after restart",
                    "Temporarily enable GC logging: `-verbose:gc -XX:+PrintGCDetails`",
                ],
                "confidence": 0.91,
                "tags": ["jvm", "memory", "immediate"],
            },
            {
                "priority": "CRITICAL", "impact": "HIGH",
                "title": "Increase JVM heap allocation to match actual workload",
                "description": (
                    "Heap is allocated below the workload's actual peak requirement. "
                    "Increase `-Xmx` within the container's memory limit."
                ),
                "action_items": [
                    "Set `-Xmx4g -Xms2g` (or 75% of container memory limit)",
                    "Enable G1GC: `-XX:+UseG1GC -XX:MaxGCPauseMillis=200`",
                    "Set container `resources.limits.memory` = JVM `-Xmx` + 512 Mi overhead",
                    "Restart to apply; monitor `jvm_memory_used_bytes` ratio",
                ],
                "confidence": 0.88,
                "tags": ["jvm", "heap", "memory"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Investigate and fix memory leak in caching layer",
                "description": (
                    "GC root analysis indicates objects are retained in cache structures "
                    "beyond their TTL. Add size caps and eviction policies."
                ),
                "action_items": [
                    "Analyse heap dump with Eclipse MAT: look for largest retained sets",
                    "Add size limit to all Caffeine / Guava caches: `maximumSize(10_000)`",
                    "Add TTL eviction: `expireAfterAccess(10, MINUTES)`",
                    "Remove `ThreadLocal` usage or ensure explicit cleanup via `remove()`",
                ],
                "confidence": 0.80,
                "tags": ["memory", "leak", "cache"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Add JVM memory alerting before heap exhaustion",
                "description": (
                    "No alert fired until the JVM was in GC storm. "
                    "Add proactive thresholds to catch memory growth early."
                ),
                "action_items": [
                    "Alert when `jvm_memory_used_bytes / jvm_memory_max_bytes > 0.80`",
                    "Alert when GC pause exceeds 500 ms",
                    "Alert on RISING trend in old-gen occupancy over 30 min",
                    "Add Grafana heap + GC panel to service dashboard",
                ],
                "confidence": 0.92,
                "tags": ["monitoring", "alerting", "jvm"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Enable continuous heap profiling in production",
                "description": (
                    "Continuous profiling allows detection of memory leaks before they cause incidents."
                ),
                "action_items": [
                    "Enable async-profiler or Pyroscope in always-on mode (< 1% overhead)",
                    "Configure heap allocation sampling: `--alloc=512k`",
                    "Integrate profiling data with your observability platform",
                ],
                "confidence": 0.78,
                "tags": ["profiling", "memory", "observability"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Redesign large-payload processing to use streaming",
                "description": (
                    "Large objects held in old-gen during batch processing are the primary "
                    "driver of GC pressure. Stream processing eliminates this class of leak."
                ),
                "action_items": [
                    "Replace in-memory aggregation with streaming APIs (Java Streams, Project Reactor)",
                    "Use `InputStream` / `OutputStream` for large file processing instead of byte arrays",
                    "Set max request body size limits: `spring.servlet.multipart.max-file-size=10MB`",
                    "Add integration test with 10× normal payload sizes",
                ],
                "confidence": 0.77,
                "tags": ["architecture", "streaming", "memory"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Introduce memory SLO and automated canary analysis",
                "description": (
                    "Add a memory-usage SLO gate in the CI/CD pipeline so deployments that "
                    "increase heap usage are automatically blocked."
                ),
                "action_items": [
                    "Define SLO: p99 heap usage < 70% of max after 30 min warm-up",
                    "Run load test on every deployment; compare heap growth vs baseline",
                    "Fail deployment if heap growth rate > 5% per hour",
                ],
                "confidence": 0.74,
                "tags": ["slo", "canary", "memory"],
            },
        ],
    ),

    # ── Network / connectivity degradation ────────────────────────────────────
    "network": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Add HTTP client connect and read timeouts",
                "description": (
                    "Missing timeouts left threads blocked indefinitely on network calls. "
                    "Adding them immediately bounds the blast radius."
                ),
                "action_items": [
                    "Set `connectTimeout=3s` and `readTimeout=10s` on all HTTP clients",
                    "For WebClient: `.responseTimeout(Duration.ofSeconds(10))`",
                    "For RestTemplate: `HttpComponentsClientHttpRequestFactory` with timeout config",
                    "Verify no bean definition silently overrides the timeout",
                ],
                "confidence": 0.95,
                "tags": ["network", "timeout", "http-client"],
            },
            {
                "priority": "CRITICAL", "impact": "HIGH",
                "title": "Enable circuit breaker to stop cascading retries",
                "description": (
                    "Without a circuit breaker, each retry worsens network congestion. "
                    "Open the circuit to fail fast and protect the upstream."
                ),
                "action_items": [
                    "Add Resilience4j circuit breaker to affected call sites immediately",
                    "Set: failureRateThreshold=50%, waitDurationInOpenState=30s",
                    "Return cached / fallback response while circuit is open",
                    "Monitor `resilience4j_circuitbreaker_state` metric",
                ],
                "confidence": 0.90,
                "tags": ["circuit-breaker", "resilience", "network"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Replace linear retries with exponential backoff and jitter",
                "description": (
                    "Linear retries during the incident caused a retry storm. "
                    "Exponential backoff with jitter prevents thundering-herd behaviour."
                ),
                "action_items": [
                    "Implement: maxAttempts=3, initialDelay=100 ms, multiplier=2.0, maxDelay=10 s",
                    "Add random jitter: ± 20% of computed delay",
                    "Cap total retry duration to 30 s",
                    "Log retry attempts with attempt number and delay",
                ],
                "confidence": 0.87,
                "tags": ["retry", "backoff", "resilience"],
            },
            {
                "priority": "HIGH", "impact": "MEDIUM",
                "title": "Add network call latency alerting",
                "description": (
                    "The network degradation was not detected until user impact was severe. "
                    "Add latency thresholds per dependency."
                ),
                "action_items": [
                    "Alert when p99 outbound latency to any dependency > 1 s for > 2 min",
                    "Add per-dependency latency histogram panels to Grafana",
                    "Label outbound calls with `service` and `endpoint` tags for granular alerting",
                ],
                "confidence": 0.89,
                "tags": ["monitoring", "alerting", "network"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Configure TCP keepalive and connection pool settings",
                "description": (
                    "Stale connections in the pool exacerbated the impact. "
                    "Tune TCP keepalive and idle connection eviction."
                ),
                "action_items": [
                    "Set `keepAliveTime=30s` on HTTP connection pool (Apache HttpClient / OkHttp)",
                    "Set `idleConnectionTimeout=60s` to evict stale connections proactively",
                    "Enable TCP keepalive at OS level: `net.ipv4.tcp_keepalive_time=60`",
                ],
                "confidence": 0.80,
                "tags": ["network", "tcp", "connection-pool"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Adopt a service mesh for automatic mTLS, retries, and observability",
                "description": (
                    "A service mesh (Istio / Linkerd) enforces uniform network policies across "
                    "all services, eliminating per-service timeout and retry configuration drift."
                ),
                "action_items": [
                    "Evaluate Istio or Linkerd for the platform",
                    "Deploy sidecar proxies; migrate timeout and retry rules to VirtualService",
                    "Enable distributed tracing via Jaeger / Tempo automatically",
                    "Use Kiali for real-time service topology and traffic visualisation",
                ],
                "confidence": 0.78,
                "tags": ["service-mesh", "istio", "architecture"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Run quarterly chaos engineering experiments on network paths",
                "description": (
                    "Validate that all circuit breakers and timeouts behave as expected "
                    "under real network failure conditions."
                ),
                "action_items": [
                    "Use Chaos Monkey or `tc netem` to inject latency and packet loss",
                    "Validate circuit breaker opens within expected threshold",
                    "Validate fallback responses are served during open circuit",
                    "Document results in runbook",
                ],
                "confidence": 0.76,
                "tags": ["chaos-engineering", "resilience", "testing"],
            },
        ],
    ),

    # ── Bad deployment ────────────────────────────────────────────────────────
    "deployment": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Roll back the deployment immediately",
                "description": (
                    "The current deployment introduced a breaking change causing the incident. "
                    "Rolling back is the fastest path to service restoration."
                ),
                "action_items": [
                    "Execute: `kubectl rollout undo deployment/<service-name>`",
                    "Verify rollback status: `kubectl rollout status deployment/<service-name>`",
                    "Confirm error rate drops to baseline in Grafana",
                    "Notify on-call and stakeholders of rollback decision",
                ],
                "confidence": 0.96,
                "tags": ["deployment", "rollback", "kubernetes"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Identify the breaking change in the rolled-back version",
                "description": (
                    "Understanding the root change prevents the same issue on re-deploy."
                ),
                "action_items": [
                    "Run: `git diff <previous-tag>..<failed-tag>` to identify changes",
                    "Check transitive dependency updates: `mvn dependency:tree -Dverbose`",
                    "Review startup logs for bean creation / configuration exceptions",
                    "Check environment-specific config diff between staging and production",
                ],
                "confidence": 0.88,
                "tags": ["deployment", "debugging", "root-cause"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "CRITICAL",
                "title": "Add canary deployment gate with automated smoke tests",
                "description": (
                    "The full rollout proceeded without validating the new version. "
                    "A canary gate would have contained impact to < 5% of traffic."
                ),
                "action_items": [
                    "Deploy to 5% canary; gate on error rate < 1% for 15 minutes",
                    "Add Argo Rollouts or Flagger for automated progressive delivery",
                    "Add smoke-test suite that executes critical user journeys post-deploy",
                    "Auto-rollback if error rate exceeds threshold during canary",
                ],
                "confidence": 0.90,
                "tags": ["deployment", "canary", "progressive-delivery"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Pin all dependency versions to exact semver",
                "description": (
                    "A transitive dependency version change caused incompatibility. "
                    "Exact version pinning prevents non-deterministic builds."
                ),
                "action_items": [
                    "Replace range constraints (e.g., `^1.2.0`) with exact pins (`1.2.3`)",
                    "Use `npm ci` (not `npm install`) in CI pipelines",
                    "Enable Maven `dependency:lock` plugin or Gradle dependency locking",
                    "Run `dependabot` / `renovate` with PR-based update strategy only",
                ],
                "confidence": 0.86,
                "tags": ["dependency", "build", "reproducibility"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Add readiness probe validation to deployment pipeline",
                "description": (
                    "Traffic was routed to pods before they were healthy. "
                    "A proper readiness probe would have prevented premature traffic cutover."
                ),
                "action_items": [
                    "Ensure `/actuator/health/readiness` checks all downstream dependencies",
                    "Set `initialDelaySeconds=30, failureThreshold=3, periodSeconds=10`",
                    "Block deployment promotion until all pods pass readiness for 2 consecutive checks",
                ],
                "confidence": 0.88,
                "tags": ["kubernetes", "readiness-probe", "deployment"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Implement environment parity between staging and production",
                "description": (
                    "Environment-specific config differences masked the issue in staging. "
                    "Eliminate configuration drift between environments."
                ),
                "action_items": [
                    "Adopt Infrastructure-as-Code (Terraform/Helm) for all environment config",
                    "Use a single Helm chart with environment-specific `values.yaml` overrides",
                    "Add CI step: diff production vs staging config before each deploy",
                    "Run full integration tests against production-like infrastructure in staging",
                ],
                "confidence": 0.82,
                "tags": ["configuration", "iac", "environment-parity"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Adopt GitOps workflow with mandatory peer review for production deployments",
                "description": (
                    "Deployments to production should require at least one peer review "
                    "and a CI green signal, preventing accidental breaking changes."
                ),
                "action_items": [
                    "Implement Argo CD or Flux for GitOps-based deployments",
                    "Require 2 reviewers for PRs that change production manifests",
                    "Add mandatory passing CI (lint, test, security scan) before merge",
                    "Keep production deployment history auditable in Git",
                ],
                "confidence": 0.80,
                "tags": ["gitops", "governance", "deployment"],
            },
        ],
    ),

    # ── Payment gateway timeout ────────────────────────────────────────────────
    "payment": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Add timeout and circuit breaker to payment gateway HTTP client",
                "description": (
                    "Missing timeout caused threads to block indefinitely on the degraded gateway. "
                    "Adding timeout + circuit breaker immediately bounds the impact."
                ),
                "action_items": [
                    "Set payment gateway HTTP timeout: connectTimeout=3s, readTimeout=15s",
                    "Add circuit breaker: failureRateThreshold=30%, waitDurationInOpenState=60s",
                    "Return 503 with `Retry-After: 60` during open circuit",
                    "Queue pending transactions in Redis for retry after circuit closes",
                ],
                "confidence": 0.94,
                "tags": ["payment", "timeout", "circuit-breaker"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Enable pending-transaction retry queue",
                "description": (
                    "Transactions that failed during the incident should be retried idempotently "
                    "once the gateway recovers."
                ),
                "action_items": [
                    "Publish failed transactions to a dead-letter queue (Kafka / SQS DLQ)",
                    "Implement idempotent retry consumer with exponential backoff",
                    "Verify idempotency key is stored and checked before each retry",
                    "Alert when DLQ depth > 100 messages",
                ],
                "confidence": 0.87,
                "tags": ["payment", "retry", "idempotency"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "CRITICAL",
                "title": "Move payment processing to async queue with transactional outbox",
                "description": (
                    "Synchronous payment calls in the request thread block under gateway degradation. "
                    "Async processing via outbox pattern provides durability and resilience."
                ),
                "action_items": [
                    "Persist payment intent to DB + outbox table in the same transaction",
                    "Async worker reads outbox and calls gateway; retries safely on failure",
                    "Implement idempotency key on every outbox record",
                    "Expose payment status via polling or webhook callback to the client",
                ],
                "confidence": 0.86,
                "tags": ["payment", "async", "outbox-pattern"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Add payment gateway health check and SLA monitoring",
                "description": (
                    "The gateway degradation was detected reactively. "
                    "Proactive monitoring of gateway response times prevents this."
                ),
                "action_items": [
                    "Add synthetic canary check: ping gateway health endpoint every 30 s",
                    "Alert when p95 gateway latency > 5 s",
                    "Track gateway success rate separately from application error rate",
                    "Add gateway SLA dashboard to the payments runbook",
                ],
                "confidence": 0.90,
                "tags": ["monitoring", "payment", "sla"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Implement payment-specific bulkhead to isolate failure",
                "description": (
                    "Payment threads compete with other I/O threads. "
                    "A dedicated thread pool (bulkhead) isolates payment failures."
                ),
                "action_items": [
                    "Configure Resilience4j Bulkhead: maxConcurrentCalls=20, maxWaitDuration=1s",
                    "Give payment executor its own thread pool: size=20, queueCapacity=100",
                    "Return 429 when bulkhead is full instead of blocking",
                    "Monitor `resilience4j_bulkhead_available_concurrent_calls`",
                ],
                "confidence": 0.83,
                "tags": ["payment", "bulkhead", "resilience"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "CRITICAL",
                "title": "Integrate a secondary payment gateway as automatic failover",
                "description": (
                    "A single gateway is a critical single point of failure. "
                    "Multi-gateway routing provides resilience against provider outages."
                ),
                "action_items": [
                    "Integrate a secondary provider (e.g., Adyen, PayPal, Braintree)",
                    "Implement health-score-based routing: primary for scores > 0.95, secondary otherwise",
                    "Test failover with chaos engineering quarterly",
                    "Ensure PCI scope is maintained for the secondary gateway",
                ],
                "confidence": 0.80,
                "tags": ["payment", "multi-gateway", "architecture"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Adopt event sourcing for payment state machine",
                "description": (
                    "Event sourcing provides an immutable audit trail of payment state transitions "
                    "and makes recovery after partial failures deterministic."
                ),
                "action_items": [
                    "Model payment lifecycle as a state machine (INITIATED → PROCESSING → SETTLED / FAILED)",
                    "Persist events to an append-only event store (EventStoreDB / Kafka)",
                    "Rebuild payment state by replaying events for recovery",
                    "Use process manager pattern for cross-service saga coordination",
                ],
                "confidence": 0.70,
                "tags": ["event-sourcing", "payment", "architecture"],
            },
        ],
    ),

    # ── Auth / token failure ──────────────────────────────────────────────────
    "auth": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Revert signing key rotation and restore previous key",
                "description": (
                    "The hard key rotation invalidated all in-flight sessions. "
                    "Restoring the previous key allows existing sessions to validate again."
                ),
                "action_items": [
                    "Re-deploy the previous signing key to the auth service secret store",
                    "Verify token validation succeeds for existing sessions",
                    "Notify users who were logged out to re-authenticate",
                    "Pause any automated key rotation jobs until the fix is in place",
                ],
                "confidence": 0.93,
                "tags": ["auth", "jwt", "key-rotation"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Implement dual-key acceptance window for in-progress rotation",
                "description": (
                    "Accept tokens signed by both the old and new keys for a 24-hour overlap period "
                    "to allow sessions to transition gracefully."
                ),
                "action_items": [
                    "Add the new key alongside the old key in the JWKS endpoint",
                    "Accept JWT `kid` header to determine which key to use for verification",
                    "Set key expiry: old key valid for 24 h after new key is activated",
                    "Monitor dual-key acceptance rate to know when old key is safe to remove",
                ],
                "confidence": 0.90,
                "tags": ["auth", "jwt", "key-rotation"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Implement dynamic key discovery via JWKS endpoint",
                "description": (
                    "Static key configuration requires a restart on rotation. "
                    "JWKS-based discovery allows live key updates without downtime."
                ),
                "action_items": [
                    "Expose `/.well-known/jwks.json` from the auth service",
                    "Configure all consuming services to fetch keys from JWKS at startup and refresh every 1 h",
                    "Cache JWKS with TTL; refresh on 401 with unknown `kid`",
                    "Test rotation: add new key to JWKS, verify consumers pick it up without restart",
                ],
                "confidence": 0.91,
                "tags": ["auth", "jwks", "jwt"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Add Redis session store HA with sentinel / cluster mode",
                "description": (
                    "A single Redis node as session store is a critical single point of failure. "
                    "Add HA to prevent session store outages from blocking authentication."
                ),
                "action_items": [
                    "Configure Redis Sentinel (3 nodes) or Redis Cluster (6 nodes) for HA",
                    "Add read replicas for session validation reads",
                    "Configure `spring.data.redis.sentinel.*` or `spring.data.redis.cluster.*`",
                    "Test failover: kill primary node; verify session validation continues",
                ],
                "confidence": 0.88,
                "tags": ["auth", "redis", "ha"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Add auth service latency and error rate alerting",
                "description": (
                    "Auth failures went undetected until user impact was broad. "
                    "Add dedicated auth observability."
                ),
                "action_items": [
                    "Alert when auth error rate > 2% for > 2 min",
                    "Alert when auth p99 latency > 500 ms",
                    "Add auth dashboard: token validation success/failure rates per service",
                    "Add synthetic auth check: validate a test token every 30 s",
                ],
                "confidence": 0.90,
                "tags": ["auth", "monitoring", "alerting"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Implement token revocation list and short-lived access tokens",
                "description": (
                    "Long-lived tokens amplify the impact of key rotation and compromise events. "
                    "Short-lived tokens (15 min) with refresh tokens limit the blast radius."
                ),
                "action_items": [
                    "Reduce access token TTL from 24 h to 15 min",
                    "Issue refresh tokens (7-day TTL) stored server-side",
                    "Implement token revocation list in Redis for immediate invalidation",
                    "Update all clients to use token refresh flow",
                ],
                "confidence": 0.82,
                "tags": ["auth", "token", "security"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Automate key rotation with zero-downtime runbook",
                "description": (
                    "Manual key rotation is error-prone and caused this incident. "
                    "Automate it with a proven runbook validated in staging."
                ),
                "action_items": [
                    "Write a rotation automation script with dry-run mode",
                    "Steps: add new key → wait 1 h → deprecate old key → wait 24 h → remove",
                    "Test in staging monthly; validate with traffic replay",
                    "Add rotation audit log to security SIEM",
                ],
                "confidence": 0.79,
                "tags": ["auth", "automation", "key-rotation"],
            },
        ],
    ),

    # ── Disk full ─────────────────────────────────────────────────────────────
    "disk": RecommendationSet(
        immediate=[
            {
                "priority": "CRITICAL", "impact": "CRITICAL",
                "title": "Free disk space immediately to restore write operations",
                "description": (
                    "100% disk utilisation prevents all write operations including DB WAL writes. "
                    "Recovering space is the only way to restore service."
                ),
                "action_items": [
                    "Delete old log files: `find /var/log -name '*.log.*' -mtime +7 -delete`",
                    "Remove core dump files: `find / -name 'core.*' -delete 2>/dev/null`",
                    "Identify largest consumers: `du -sh /* | sort -rh | head -20`",
                    "Truncate or rotate stuck log files: `> /var/log/<app>/<app>.log`",
                ],
                "confidence": 0.97,
                "tags": ["disk", "storage", "immediate"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Expand the volume or mount additional storage",
                "description": (
                    "After clearing space, provision additional capacity to prevent recurrence "
                    "while the root cause is addressed."
                ),
                "action_items": [
                    "AWS EBS: `aws ec2 modify-volume --size <new-size> --volume-id <vol-id>`",
                    "Kubernetes PVC resize: update `resources.requests.storage` in PersistentVolumeClaim",
                    "Verify filesystem is expanded after volume resize: `resize2fs /dev/<device>`",
                    "Monitor `node_filesystem_avail_bytes` after resize",
                ],
                "confidence": 0.92,
                "tags": ["disk", "storage", "kubernetes"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Configure automated log rotation and retention",
                "description": (
                    "No log rotation policy allowed unbounded growth. "
                    "Logrotate with compression and a 7-day window prevents recurrence."
                ),
                "action_items": [
                    "Configure logrotate: `daily`, `rotate 7`, `compress`, `missingok`",
                    "Set log level to `WARN` in production to reduce volume",
                    "Forward logs to a centralised store (ELK / Grafana Loki) and disable local retention",
                    "Validate: run logrotate manually and verify file sizes decrease",
                ],
                "confidence": 0.95,
                "tags": ["disk", "logging", "logrotate"],
            },
            {
                "priority": "HIGH", "impact": "CRITICAL",
                "title": "Add disk utilisation alerting at 80% threshold",
                "description": (
                    "No alert fired until 100% — too late to prevent impact. "
                    "Add tiered alerts at 80% (warning) and 90% (critical)."
                ),
                "action_items": [
                    "Add alert: `node_filesystem_avail_bytes / node_filesystem_size_bytes < 0.20`",
                    "Warning at 80%, critical at 90%",
                    "Add Grafana panel: disk usage trend with 7-day projection",
                    "Route disk critical alerts to PagerDuty with P2 priority",
                ],
                "confidence": 0.96,
                "tags": ["monitoring", "alerting", "disk"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Implement core dump collection to a separate volume",
                "description": (
                    "Core dumps written to the application volume consumed remaining space. "
                    "Redirect them to a dedicated, size-limited volume."
                ),
                "action_items": [
                    "Set `kernel.core_pattern=/mnt/coredumps/%e.%p.%t.core`",
                    "Mount a 20 Gi volume at `/mnt/coredumps` with auto-purge",
                    "Configure max core size: `ulimit -c 1024000` (1 GB limit)",
                    "Add monitoring on the coredumps volume separately",
                ],
                "confidence": 0.85,
                "tags": ["disk", "core-dump", "linux"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Migrate application logs to a centralised log aggregation platform",
                "description": (
                    "Local log files on application nodes are a disk risk and make debugging harder. "
                    "Centralised log aggregation eliminates this class of incident."
                ),
                "action_items": [
                    "Deploy Grafana Loki or Elasticsearch + Fluentd to aggregate logs",
                    "Configure application log appender to write to stdout only (K8s-native)",
                    "Set `kubectl logs` retention to 100 Mi per container",
                    "Disable local log file writing after confirming log aggregation works",
                ],
                "confidence": 0.90,
                "tags": ["logging", "loki", "architecture"],
            },
            {
                "priority": "MEDIUM", "impact": "MEDIUM",
                "title": "Add disk capacity planning and auto-expansion policy",
                "description": (
                    "Reactive disk management leads to incidents. "
                    "Proactive capacity planning with auto-expansion prevents them."
                ),
                "action_items": [
                    "Track disk usage growth rate; project 30-day runway",
                    "Alert when < 30-day runway remains at current growth rate",
                    "Configure cloud volume auto-expansion policy (AWS GP3 with auto-scaling)",
                    "Review disk allocations quarterly against actual usage trends",
                ],
                "confidence": 0.82,
                "tags": ["capacity-planning", "disk", "operations"],
            },
        ],
    ),

    # ── Service degradation / cascade (catch-all) ─────────────────────────────
    "service_degradation": RecommendationSet(
        immediate=[
            {
                "priority": "HIGH", "impact": "CRITICAL",
                "title": "Add circuit breakers to all degraded downstream calls",
                "description": (
                    "Service degradation cascaded due to missing circuit breakers. "
                    "Adding them immediately stops the cascade."
                ),
                "action_items": [
                    "Identify all calls to the degraded downstream service",
                    "Add Resilience4j circuit breaker: failureRateThreshold=50%, waitDuration=30s",
                    "Return a cached or default fallback response while circuit is open",
                    "Monitor `resilience4j_circuitbreaker_state` — verify OPEN state is reached",
                ],
                "confidence": 0.88,
                "tags": ["circuit-breaker", "resilience", "cascade"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Scale out healthy service instances to absorb retry load",
                "description": (
                    "Retry storms from the cascade are increasing load on remaining healthy instances. "
                    "Adding capacity provides breathing room."
                ),
                "action_items": [
                    "Scale healthy services by 2× current replicas",
                    "Update HPA maxReplicas if the scale-out limit was the bottleneck",
                    "Monitor p99 latency of healthy services under increased load",
                ],
                "confidence": 0.82,
                "tags": ["scaling", "cascade", "kubernetes"],
            },
        ],
        short_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Propagate downstream health to Kubernetes readiness probes",
                "description": (
                    "The load balancer routed traffic to instances that were degraded "
                    "because readiness probes did not reflect downstream health."
                ),
                "action_items": [
                    "Extend `/actuator/health/readiness` to check critical downstream dependencies",
                    "Use Spring Boot Actuator `HealthIndicator` for each dependency",
                    "Set `failureThreshold=3, periodSeconds=10` so unhealthy pods drain quickly",
                    "Test: simulate downstream failure; verify pod is removed from service endpoints",
                ],
                "confidence": 0.87,
                "tags": ["kubernetes", "readiness-probe", "health-check"],
            },
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Implement exponential backoff on all inter-service retries",
                "description": (
                    "Linear retries amplified load on the degraded service during the incident. "
                    "Exponential backoff with jitter reduces thundering-herd effects."
                ),
                "action_items": [
                    "Add Spring Retry or Resilience4j Retry to all downstream calls",
                    "Config: maxAttempts=3, waitDuration=500ms, multiplier=2, jitter=0.2",
                    "Cap total retry budget to 15 s per request",
                    "Log retry attempts with upstream service name and attempt count",
                ],
                "confidence": 0.85,
                "tags": ["retry", "backoff", "resilience"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Establish RED-metric SLO alerting for each service",
                "description": (
                    "No SLO alert fired to indicate user-facing impact early. "
                    "SLO-based alerting gives early warning before complete outage."
                ),
                "action_items": [
                    "Define SLOs: 99.9% success rate, p99 latency < 500 ms per service",
                    "Create Prometheus alerts based on error budget burn rate (fast + slow burn)",
                    "Add SLO status dashboard to Grafana",
                    "Schedule 30-min SLO review in monthly on-call meeting",
                ],
                "confidence": 0.89,
                "tags": ["slo", "alerting", "observability"],
            },
        ],
        long_term=[
            {
                "priority": "HIGH", "impact": "HIGH",
                "title": "Adopt bulkhead pattern to isolate failure domains",
                "description": (
                    "A single thread pool serves all downstream calls, allowing one slow "
                    "dependency to starve all others. Separate bulkheads isolate failures."
                ),
                "action_items": [
                    "Create dedicated thread pools per downstream service (bulkhead)",
                    "Use Resilience4j Bulkhead: maxConcurrentCalls=20 per downstream",
                    "Set maxWaitDuration=100ms so callers fail fast when bulkhead is full",
                    "Monitor bulkhead queue depth per downstream service",
                ],
                "confidence": 0.83,
                "tags": ["bulkhead", "resilience", "architecture"],
            },
            {
                "priority": "MEDIUM", "impact": "HIGH",
                "title": "Run bi-annual game days simulating dependency failures",
                "description": (
                    "Game days validate that resilience patterns behave as expected "
                    "and teams know how to respond to cascading failures."
                ),
                "action_items": [
                    "Define game day scenario: simulate downstream unavailability for 30 min",
                    "Validate: circuit breaker opens, fallbacks serve, alerts fire, on-call responds",
                    "Document gaps; add items to engineering backlog",
                    "Rotate who leads the game day — builds team-wide resilience knowledge",
                ],
                "confidence": 0.78,
                "tags": ["game-day", "chaos-engineering", "operations"],
            },
        ],
    ),
}

# Aliases so engine lookup works for hypothesis IDs from RCA
RECOMMENDATION_KB["database_connection_pool"] = RECOMMENDATION_KB["database"]
RECOMMENDATION_KB["cpu_saturation"]           = RECOMMENDATION_KB["cpu"]
RECOMMENDATION_KB["memory_exhaustion"]         = RECOMMENDATION_KB["memory"]
RECOMMENDATION_KB["network_degradation"]       = RECOMMENDATION_KB["network"]
RECOMMENDATION_KB["bad_deployment"]            = RECOMMENDATION_KB["deployment"]
RECOMMENDATION_KB["payment_gateway_timeout"]   = RECOMMENDATION_KB["payment"]
RECOMMENDATION_KB["auth_token_failure"]        = RECOMMENDATION_KB["auth"]
RECOMMENDATION_KB["disk_full"]                 = RECOMMENDATION_KB["disk"]
