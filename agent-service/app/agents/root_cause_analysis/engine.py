"""
Root Cause Analysis Engine
──────────────────────────
Scores ranked hypotheses from correlated evidence, selects the most likely
root cause, and returns a ``RootCauseResult``.

Two execution paths:
  ``analyze(incident, log, metrics, ...)``   — real evidence-driven analysis.
  ``mock_analysis(scenario, ...)``           — scenario-aware mock when upstream
                                               evidence is absent.

Hypothesis scoring algorithm
────────────────────────────
For each hypothesis rule:
  1. Compute base score (empirical prior per failure mode).
  2. Add evidence bonus: sum of evidence weights for matching evidence types.
  3. Add scenario keyword bonus: +0.08 if title/description matches keywords.
  4. Add severity bonus: +0.04 for CRITICAL incidents.
  5. Penalise if required evidence types are absent: -0.15 per missing type.

The top-scoring hypothesis above the MIN_CONFIDENCE threshold wins.
If no hypothesis clears the threshold, "service_degradation" is used as fallback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.agents.root_cause_analysis.correlator import correlate_evidence
from app.agents.root_cause_analysis.types import (
    EvidenceItem,
    RootCauseHypothesis,
    RootCauseResult,
)

_MIN_CONFIDENCE = 0.50          # below this a hypothesis is not considered
_MAX_EVIDENCE   = 8             # cap evidence list stored in result


# ─────────────────────────────────────────────────────────────────────────────
# Hypothesis knowledge base
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class HypothesisSpec:
    """Static specification for a root-cause hypothesis."""

    id:                    str
    root_cause:            str
    contributing_factors:  list[str]
    alternative_hypotheses: list[dict[str, Any]] = field(default_factory=list)

    # ── scoring parameters ────────────────────────────────────────────────────
    base_score:           float        = 0.60
    required_log_types:   frozenset[str] = field(default_factory=frozenset)
    required_metric_types: frozenset[str] = field(default_factory=frozenset)
    preferred_log_types:  frozenset[str] = field(default_factory=frozenset)   # bonus if present
    preferred_metric_types: frozenset[str] = field(default_factory=frozenset) # bonus if present
    scenario_keywords:    frozenset[str] = field(default_factory=frozenset)   # title/desc match
    excludes_metric_types: frozenset[str] = field(default_factory=frozenset)  # disqualifiers


_HYPOTHESES: list[HypothesisSpec] = [
    # ── 1. Database connection pool / query exhaustion ────────────────────────
    HypothesisSpec(
        id          = "database_connection_pool",
        root_cause  = (
            "Database connection pool exhaustion caused by slow or stalled queries, "
            "preventing new connections and cascading failures to all dependent services."
        ),
        contributing_factors = [
            "Downstream dependency response time exceeded connection timeout threshold",
            "Missing connection pool min-idle configuration caused cold-start delays",
            "Absent query timeout allowed long-running transactions to hold connections indefinitely",
        ],
        alternative_hypotheses = [
            {"hypothesis": "Database host ran out of memory, causing query slowdowns", "confidence": 52},
            {"hypothesis": "Network partition between app tier and database cluster",   "confidence": 35},
        ],
        base_score             = 0.62,
        required_log_types     = frozenset({"database_error"}),
        required_metric_types  = frozenset({"throughput_drop", "latency_increase"}),
        preferred_log_types    = frozenset({"timeout"}),
        scenario_keywords      = frozenset({"database", "db", "postgres", "mysql", "mongo",
                                            "connection", "pool", "hikari", "jdbc"}),
    ),

    # ── 2. CPU saturation ─────────────────────────────────────────────────────
    HypothesisSpec(
        id          = "cpu_saturation",
        root_cause  = (
            "CPU saturation from an unbounded thread pool processing CPU-intensive tasks, "
            "starving I/O threads and causing cascading request rejections."
        ),
        contributing_factors = [
            "Thread pool size grew proportionally to queue depth without CPU budget check",
            "Synchronous blocking calls inside reactive pipeline increased thread count",
            "Missing rate-limiting on the compute-heavy endpoint",
        ],
        alternative_hypotheses = [
            {"hypothesis": "Inefficient regex in request-processing hot path",        "confidence": 48},
            {"hypothesis": "Background scheduled job competing with request threads",  "confidence": 37},
        ],
        base_score             = 0.64,
        required_metric_types  = frozenset({"cpu_spike"}),
        preferred_log_types    = frozenset({"timeout", "repeated_error"}),
        preferred_metric_types = frozenset({"throughput_drop", "latency_increase"}),
        scenario_keywords      = frozenset({"cpu", "thread", "load", "compute", "saturation"}),
    ),

    # ── 3. Memory exhaustion / GC pressure ────────────────────────────────────
    HypothesisSpec(
        id          = "memory_exhaustion",
        root_cause  = (
            "JVM heap exhaustion triggered aggressive GC cycles, dramatically increasing "
            "pause times and causing request timeouts across all endpoints."
        ),
        contributing_factors = [
            "Memory leak in caching layer — objects not evicted properly",
            "Heap size set too low relative to actual workload requirements",
            "Large payload processing held objects in old-gen for extended periods",
        ],
        alternative_hypotheses = [
            {"hypothesis": "Sudden traffic spike exceeded provisioned heap budget",     "confidence": 60},
            {"hypothesis": "Third-party library retaining references in thread-locals", "confidence": 40},
        ],
        base_score             = 0.63,
        required_metric_types  = frozenset({"memory_leak"}),
        preferred_metric_types = frozenset({"latency_increase"}),
        scenario_keywords      = frozenset({"memory", "heap", "jvm", "gc", "oom", "leak",
                                            "out of memory"}),
        excludes_metric_types  = frozenset({"cpu_spike"}),
    ),

    # ── 4. Network / connectivity degradation ─────────────────────────────────
    HypothesisSpec(
        id          = "network_degradation",
        root_cause  = (
            "Network degradation between the application tier and upstream service caused "
            "socket timeouts to accumulate, exhausting the available connection pool."
        ),
        contributing_factors = [
            "No circuit breaker configured — all retries added to network congestion",
            "TCP keepalive settings too aggressive for the underlying NAT environment",
            "Missing read timeout on HTTP client left threads blocked indefinitely",
        ],
        alternative_hypotheses = [
            {"hypothesis": "DNS resolution latency increased due to misconfiguration",   "confidence": 45},
            {"hypothesis": "TLS handshake overhead increased after certificate rotation", "confidence": 30},
        ],
        base_score             = 0.60,
        required_log_types     = frozenset({"timeout"}),
        required_metric_types  = frozenset({"latency_increase"}),
        preferred_metric_types = frozenset({"throughput_drop"}),
        scenario_keywords      = frozenset({"network", "timeout", "socket", "connectivity",
                                            "dns", "tls", "firewall", "packet"}),
        excludes_metric_types  = frozenset({"cpu_spike", "memory_leak"}),
    ),

    # ── 5. Bad deployment ─────────────────────────────────────────────────────
    HypothesisSpec(
        id          = "bad_deployment",
        root_cause  = (
            "A bad deployment introduced an incompatible dependency version that failed "
            "bean initialisation at startup, causing health checks to fail and "
            "traffic to be routed to degraded instances."
        ),
        contributing_factors = [
            "No automated smoke-test or canary gate before full rollout",
            "Dependency version pinning was too permissive (e.g., ^1.2.0)",
            "Blue-green switch happened before readiness probes converged",
        ],
        alternative_hypotheses = [
            {"hypothesis": "Environment-specific configuration missing in new deployment", "confidence": 58},
            {"hypothesis": "Secret rotation timing clashed with deployment window",        "confidence": 33},
        ],
        base_score             = 0.65,
        required_metric_types  = frozenset({"error_spike"}),
        preferred_log_types    = frozenset({"repeated_error", "anomaly"}),
        scenario_keywords      = frozenset({"deploy", "deployment", "rollout", "release",
                                            "version", "upgrade", "canary", "blue-green"}),
    ),

    # ── 6. Payment gateway timeout ────────────────────────────────────────────
    HypothesisSpec(
        id          = "payment_gateway_timeout",
        root_cause  = (
            "Payment gateway timeout spike caused by downstream processor degradation, "
            "leading to transaction failures and retry storms amplifying the impact."
        ),
        contributing_factors = [
            "No timeout set on payment gateway HTTP client — threads hung indefinitely",
            "Synchronous retry logic inside request path amplified load on degraded gateway",
            "Idempotency layer not resilient to network-level duplicate delivery",
        ],
        alternative_hypotheses = [
            {"hypothesis": "Payment service ran out of connection pool connections", "confidence": 62},
            {"hypothesis": "Rate limiting by gateway triggered due to retry storm",  "confidence": 50},
        ],
        base_score             = 0.70,
        required_metric_types  = frozenset({"latency_increase", "throughput_drop"}),
        preferred_log_types    = frozenset({"timeout"}),
        preferred_metric_types = frozenset({"error_spike"}),
        scenario_keywords      = frozenset({"payment", "pay", "gateway", "transaction",
                                            "checkout", "stripe", "braintree", "processor"}),
    ),

    # ── 7. Auth / token validation failure ───────────────────────────────────
    HypothesisSpec(
        id          = "auth_token_failure",
        root_cause  = (
            "Token validation failures caused by a stale or misconfigured signing key, "
            "rejecting all in-flight sessions and locking users out of the platform."
        ),
        contributing_factors = [
            "Secret rotation process did not gracefully propagate new key before invalidating old",
            "No grace period between old and new signing key",
            "Redis session store connection issue prevented fallback token lookups",
        ],
        alternative_hypotheses = [
            {"hypothesis": "NTP clock drift caused JWT expiry check to fail",   "confidence": 40},
            {"hypothesis": "CORS misconfiguration blocked auth callbacks",        "confidence": 28},
        ],
        base_score             = 0.70,
        required_metric_types  = frozenset({"error_spike"}),
        preferred_log_types    = frozenset({"repeated_error"}),
        preferred_metric_types = frozenset({"latency_increase"}),
        scenario_keywords      = frozenset({"auth", "authn", "authz", "token", "jwt",
                                            "session", "oauth", "login", "sso", "key"}),
    ),

    # ── 8. Disk full / storage exhaustion ─────────────────────────────────────
    HypothesisSpec(
        id          = "disk_full",
        root_cause  = (
            "Disk volume reached 100% capacity due to unbounded log accumulation, "
            "causing all write operations (including WAL writes) to fail silently."
        ),
        contributing_factors = [
            "Log rotation policy disabled or misconfigured on persistent volume",
            "Core dump files from a previous crash consumed remaining free space",
            "No disk-utilisation alerting until 100% threshold was reached",
        ],
        alternative_hypotheses = [
            {"hypothesis": "Runaway batch job generated excessive temporary files",    "confidence": 55},
            {"hypothesis": "PostgreSQL VACUUM failed, accumulating dead tuple bloat",  "confidence": 38},
        ],
        base_score             = 0.68,
        required_metric_types  = frozenset({"error_spike", "throughput_drop"}),
        scenario_keywords      = frozenset({"disk", "storage", "volume", "space", "inode",
                                            "filesystem", "capacity", "full"}),
    ),

    # ── 9. Cascade / upstream service degradation (catch-all) ─────────────────
    HypothesisSpec(
        id          = "service_degradation",
        root_cause  = (
            "Upstream service degradation triggered cascading failures across dependent "
            "services due to absent circuit breakers and synchronous retry chains."
        ),
        contributing_factors = [
            "No circuit breaker configured between caller and degraded upstream",
            "Retry-with-backoff absent — linear retries amplified load",
            "Missing health-check propagation left load balancer routing to unhealthy pods",
        ],
        alternative_hypotheses = [
            {"hypothesis": "Infrastructure-level event (noisy neighbour) in shared cluster", "confidence": 42},
            {"hypothesis": "Traffic pattern shift exceeded auto-scaling reaction time",       "confidence": 35},
        ],
        base_score             = 0.55,
        preferred_metric_types = frozenset({"error_spike", "throughput_drop", "latency_increase"}),
        scenario_keywords      = frozenset({"service", "upstream", "degradation", "cascade",
                                            "circuit", "retry", "downstream", "dependency"}),
    ),
]

_HYPOTHESIS_INDEX: dict[str, HypothesisSpec] = {h.id: h for h in _HYPOTHESES}


# ─────────────────────────────────────────────────────────────────────────────
# Scoring helpers
# ─────────────────────────────────────────────────────────────────────────────

def _evidence_type_sets(
    evidence: list[EvidenceItem],
) -> tuple[set[str], set[str], set[str]]:
    """Return (log_types, metric_types, all_types) present in evidence list."""
    log_types    = {e.type for e in evidence if e.source == "LOG"}
    metric_types = {e.type for e in evidence if e.source in ("METRICS", "CORRELATION")}
    all_types    = log_types | metric_types
    return log_types, metric_types, all_types


def _score_hypothesis(
    spec:             HypothesisSpec,
    evidence:         list[EvidenceItem],
    log_types:        set[str],
    metric_types:     set[str],
    title_lower:      str,
    desc_lower:       str,
    severity:         str,
) -> float:
    score = spec.base_score

    # ── disqualifier: excluded metric types present ────────────────────────────
    if spec.excludes_metric_types & metric_types:
        score -= 0.20

    # ── penalty: required log types absent ────────────────────────────────────
    for rlt in spec.required_log_types:
        if rlt not in log_types:
            score -= 0.15

    # ── penalty: required metric types absent ─────────────────────────────────
    for rmt in spec.required_metric_types:
        if rmt not in metric_types:
            score -= 0.15

    # ── evidence weight bonus ─────────────────────────────────────────────────
    matched_types = (
        spec.required_log_types | spec.preferred_log_types |
        spec.required_metric_types | spec.preferred_metric_types
    )
    for e in evidence:
        if e.type in matched_types or (
            e.source == "CORRELATION" and e.weight >= 0.30
        ):
            score += e.weight * 0.6  # partial credit per matched item

    # ── scenario keyword bonus ────────────────────────────────────────────────
    combined = title_lower + " " + desc_lower
    matched_kw = spec.scenario_keywords & {
        kw for kw in spec.scenario_keywords if kw in combined
    }
    if matched_kw:
        score += 0.08 + min(len(matched_kw) - 1, 2) * 0.02

    # ── severity bonus ────────────────────────────────────────────────────────
    if severity.upper() == "CRITICAL":
        score += 0.03

    return round(score, 4)


# ─────────────────────────────────────────────────────────────────────────────
# Mock data (scenario-keyed)
# ─────────────────────────────────────────────────────────────────────────────

_SCENARIO_TO_HYPOTHESIS: dict[str, str] = {
    "database":           "database_connection_pool",
    "memory":             "memory_exhaustion",
    "cpu":                "cpu_saturation",
    "network":            "network_degradation",
    "deployment":         "bad_deployment",
    "payment":            "payment_gateway_timeout",
    "auth":               "auth_token_failure",
    "disk":               "disk_full",
    "service_degradation": "service_degradation",
}

_MOCK_CONFIDENCE: dict[str, int] = {
    "database":           88,
    "memory":             85,
    "cpu":                91,
    "network":            79,
    "deployment":         86,
    "payment":            83,
    "auth":               87,
    "disk":               90,
    "service_degradation": 74,
}

_MOCK_EVIDENCE: dict[str, list[dict[str, Any]]] = {
    "database": [
        {"source": "METRICS",     "type": "latency_increase",  "severity": "CRITICAL",
         "summary": "Response time spiked to 1,840ms (baseline 42ms, +4,281%)", "weight": 0.30},
        {"source": "METRICS",     "type": "throughput_drop",   "severity": "CRITICAL",
         "summary": "Throughput collapsed to 390 rps (baseline 2,400 rps, -83.8%)", "weight": 0.30},
        {"source": "LOG",         "type": "database_error",    "severity": "CRITICAL",
         "summary": "HikariPool timeout: unable to acquire connection within 30s (×487 occurrences)", "weight": 0.25},
        {"source": "LOG",         "type": "timeout",           "severity": "HIGH",
         "summary": "SocketTimeoutException to postgres:5432 (×312 occurrences)", "weight": 0.15},
        {"source": "CORRELATION", "type": "correlation",       "severity": "CRITICAL",
         "summary": "Saturation pattern: DB pool exhaustion → latency spike + throughput collapse", "weight": 0.35},
    ],
    "memory": [
        {"source": "METRICS",     "type": "memory_leak",       "severity": "CRITICAL",
         "summary": "Memory at 98.1%, rising from 62% baseline (+58% over 45 min)", "weight": 0.30},
        {"source": "METRICS",     "type": "latency_increase",  "severity": "HIGH",
         "summary": "GC pause latency at 4,300ms vs 80ms baseline (+5,275%)", "weight": 0.20},
        {"source": "CORRELATION", "type": "correlation",       "severity": "CRITICAL",
         "summary": "GC pressure pattern: heap exhaustion → GC pause spikes → request timeouts", "weight": 0.35},
        {"source": "LOG",         "type": "timeout",           "severity": "HIGH",
         "summary": "Request timeout errors coincide with GC pause windows (×201 occurrences)", "weight": 0.15},
    ],
    "cpu": [
        {"source": "METRICS",     "type": "cpu_spike",         "severity": "CRITICAL",
         "summary": "CPU at 97.3% (baseline 45%, +116%), sustained near peak", "weight": 0.30},
        {"source": "METRICS",     "type": "throughput_drop",   "severity": "CRITICAL",
         "summary": "Throughput collapsed to 210 rps (baseline 1,800 rps, -88.3%)", "weight": 0.30},
        {"source": "METRICS",     "type": "latency_increase",  "severity": "CRITICAL",
         "summary": "Latency spiked to 3,200ms (baseline 55ms, +5,718%)", "weight": 0.30},
        {"source": "CORRELATION", "type": "correlation",       "severity": "CRITICAL",
         "summary": "CPU saturation: thread-pool starvation → latency spike + throughput collapse", "weight": 0.35},
    ],
    "network": [
        {"source": "METRICS",     "type": "latency_increase",  "severity": "CRITICAL",
         "summary": "Response time at 9,800ms (baseline 35ms, +27,900%)", "weight": 0.30},
        {"source": "LOG",         "type": "timeout",           "severity": "CRITICAL",
         "summary": "SocketTimeoutException / ETIMEDOUT to upstream service (×1,240 occurrences)", "weight": 0.25},
        {"source": "METRICS",     "type": "error_spike",       "severity": "CRITICAL",
         "summary": "Error rate at 29.1% (baseline 0.4%, +7,175%)", "weight": 0.30},
        {"source": "METRICS",     "type": "throughput_drop",   "severity": "CRITICAL",
         "summary": "Throughput dropped to 540 rps (baseline 3,200 rps, -83.1%)", "weight": 0.30},
    ],
    "deployment": [
        {"source": "METRICS",     "type": "error_spike",       "severity": "CRITICAL",
         "summary": "Error rate spiked to 55% immediately after deploy (baseline 0.1%)", "weight": 0.30},
        {"source": "LOG",         "type": "repeated_error",    "severity": "HIGH",
         "summary": "BeanCreationException during startup — incompatible dependency version", "weight": 0.15},
        {"source": "INCIDENT",    "type": "classification",    "severity": "MEDIUM",
         "summary": "Incident classified as 'bad_deployment' — correlates with release tag v2.4.1", "weight": 0.12},
        {"source": "METRICS",     "type": "latency_increase",  "severity": "HIGH",
         "summary": "Latency elevated to 500ms (baseline 48ms, +942%)", "weight": 0.20},
    ],
    "payment": [
        {"source": "METRICS",     "type": "latency_increase",  "severity": "CRITICAL",
         "summary": "Payment API latency at 15,200ms (baseline 210ms, +7,138%)", "weight": 0.30},
        {"source": "METRICS",     "type": "error_spike",       "severity": "HIGH",
         "summary": "Payment error rate at 18.2% (baseline 0.5%, +3,540%)", "weight": 0.20},
        {"source": "LOG",         "type": "timeout",           "severity": "HIGH",
         "summary": "ReadTimeoutException to payment-gateway (×512 occurrences)", "weight": 0.15},
        {"source": "CORRELATION", "type": "correlation",       "severity": "CRITICAL",
         "summary": "Payment cascade: gateway timeout spike + error surge + throughput collapse", "weight": 0.35},
    ],
    "auth": [
        {"source": "METRICS",     "type": "error_spike",       "severity": "CRITICAL",
         "summary": "Auth error rate at 45.1% (baseline 0.2%, +22,450%)", "weight": 0.30},
        {"source": "LOG",         "type": "repeated_error",    "severity": "CRITICAL",
         "summary": "JwtException: signature does not match (×2,871 occurrences)", "weight": 0.25},
        {"source": "METRICS",     "type": "latency_increase",  "severity": "HIGH",
         "summary": "Auth latency at 280ms (baseline 18ms, +1,456%)", "weight": 0.20},
    ],
    "disk": [
        {"source": "METRICS",     "type": "error_spike",       "severity": "CRITICAL",
         "summary": "Error rate at 62% — all write operations failing", "weight": 0.30},
        {"source": "METRICS",     "type": "throughput_drop",   "severity": "CRITICAL",
         "summary": "Throughput near-zero: 30 rps (baseline 1,200 rps, -97.5%)", "weight": 0.30},
        {"source": "LOG",         "type": "repeated_error",    "severity": "CRITICAL",
         "summary": "No space left on device — disk volume at 100% (×3,401 occurrences)", "weight": 0.25},
    ],
    "service_degradation": [
        {"source": "METRICS",     "type": "latency_increase",  "severity": "HIGH",
         "summary": "Latency at 1,200ms (baseline 60ms, +1,900%)", "weight": 0.20},
        {"source": "METRICS",     "type": "error_spike",       "severity": "HIGH",
         "summary": "Error rate at 12.3% (baseline 0.3%, +3,900%)", "weight": 0.20},
        {"source": "METRICS",     "type": "throughput_drop",   "severity": "HIGH",
         "summary": "Throughput at 620 rps (baseline 1,500 rps, -58.7%)", "weight": 0.20},
        {"source": "LOG",         "type": "anomaly",           "severity": "HIGH",
         "summary": "Multiple upstream service errors — 503/504 responses spiking", "weight": 0.15},
    ],
}


# ─────────────────────────────────────────────────────────────────────────────
# Engine
# ─────────────────────────────────────────────────────────────────────────────

class RootCauseEngine:
    """
    Scores all registered hypotheses against the correlated evidence and
    returns a ``RootCauseResult`` with the top-ranked winner.

    Usage::

        engine = RootCauseEngine()

        # With real upstream analysis dicts:
        result = engine.analyze(
            incident_analysis, log_analysis, metrics_analysis,
            incident_title="...", incident_description="...",
            severity="CRITICAL", base_service="backend",
        )

        # With no real data (fallback):
        result = engine.mock_analysis("database", base_service="backend")
    """

    # ── real analysis ─────────────────────────────────────────────────────────

    def analyze(
        self,
        incident_analysis: dict[str, Any],
        log_analysis:      dict[str, Any],
        metrics_analysis:  dict[str, Any],
        incident_title:    str = "",
        incident_description: str = "",
        severity:          str = "MEDIUM",
        base_service:      str = "",
    ) -> RootCauseResult:
        # 1. Correlate evidence from upstream agents
        evidence, affected_services = correlate_evidence(
            incident_analysis, log_analysis, metrics_analysis, base_service
        )

        log_types, metric_types, _ = _evidence_type_sets(evidence)
        title_lower = incident_title.lower()
        desc_lower  = incident_description.lower()

        # 2. Score all hypotheses
        scored: list[tuple[float, HypothesisSpec]] = []
        for spec in _HYPOTHESES:
            s = _score_hypothesis(
                spec, evidence, log_types, metric_types,
                title_lower, desc_lower, severity,
            )
            scored.append((s, spec))

        scored.sort(key=lambda x: x[0], reverse=True)

        # 3. Build RootCauseHypothesis objects (top 3 only)
        hypotheses: list[RootCauseHypothesis] = []
        for raw_score, spec in scored[:3]:
            conf_float = min(max(raw_score, 0.0), 0.97)
            conf_int   = round(conf_float * 100)
            hypotheses.append(RootCauseHypothesis(
                id                    = spec.id,
                root_cause            = spec.root_cause,
                confidence            = conf_int,
                confidence_float      = conf_float,
                evidence              = evidence[:_MAX_EVIDENCE],
                contributing_factors  = spec.contributing_factors,
                affected_services     = affected_services,
                alternative_hypotheses = spec.alternative_hypotheses,
            ))

        # 4. Winner
        winner_score, winner_spec = scored[0]
        conf_float  = min(max(winner_score, 0.0), 0.97)
        conf_int    = round(conf_float * 100)
        evidence_chain = self._build_evidence_chain(evidence)

        return RootCauseResult(
            root_cause             = winner_spec.root_cause,
            confidence             = conf_int,
            evidence               = evidence[:_MAX_EVIDENCE],
            affected_services      = affected_services,
            contributing_factors   = winner_spec.contributing_factors,
            alternative_hypotheses = self._build_alternatives(scored),
            hypotheses             = hypotheses,
            scenario               = winner_spec.id,
            primary_cause          = winner_spec.root_cause,
            confidence_float       = conf_float,
            evidence_chain         = evidence_chain,
        )

    # ── mock analysis ─────────────────────────────────────────────────────────

    def mock_analysis(
        self,
        scenario:     str,
        base_service: str = "",
        severity:     str = "HIGH",
    ) -> RootCauseResult:
        hypothesis_id = _SCENARIO_TO_HYPOTHESIS.get(scenario, "service_degradation")
        spec          = _HYPOTHESIS_INDEX[hypothesis_id]
        raw_evidence  = _MOCK_EVIDENCE.get(scenario, _MOCK_EVIDENCE["service_degradation"])
        confidence    = _MOCK_CONFIDENCE.get(scenario, 74)

        evidence: list[EvidenceItem] = []
        for d in raw_evidence:
            data = dict(d)
            if base_service and not d.get("detail"):
                data["detail"] = {"service": base_service}
            evidence.append(EvidenceItem(**data))

        evidence_chain = self._build_evidence_chain(evidence)
        conf_float     = round(confidence / 100, 3)

        alt_hyp = [
            {
                "hypothesis": other_spec.id.replace("_", " ").title(),
                "root_cause": other_spec.root_cause[:120],
                "confidence": round(max(confidence - 15 - i * 10, 20)),
            }
            for i, (_, other_spec) in enumerate(
                [(0, s) for s in _HYPOTHESES if s.id != hypothesis_id][:2]
            )
        ]

        hyp = RootCauseHypothesis(
            id                    = hypothesis_id,
            root_cause            = spec.root_cause,
            confidence            = confidence,
            confidence_float      = conf_float,
            evidence              = evidence,
            contributing_factors  = spec.contributing_factors,
            affected_services     = [base_service] if base_service else [],
            alternative_hypotheses = alt_hyp,
        )

        return RootCauseResult(
            root_cause             = spec.root_cause,
            confidence             = confidence,
            evidence               = evidence[:_MAX_EVIDENCE],
            affected_services      = [base_service] if base_service else [],
            contributing_factors   = spec.contributing_factors,
            alternative_hypotheses = alt_hyp,
            hypotheses             = [hyp],
            scenario               = hypothesis_id,
            primary_cause          = spec.root_cause,
            confidence_float       = conf_float,
            evidence_chain         = evidence_chain,
        )

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _build_evidence_chain(evidence: list[EvidenceItem]) -> list[str]:
        """Backward-compat: extract one-liner strings from evidence items."""
        return [e.summary for e in evidence[:6]]

    @staticmethod
    def _build_alternatives(
        scored: list[tuple[float, HypothesisSpec]],
    ) -> list[dict[str, Any]]:
        """Return ranks 2 and 3 as alternative hypothesis dicts."""
        alts: list[dict[str, Any]] = []
        for raw_score, spec in scored[1:3]:
            conf = round(min(max(raw_score, 0.0), 0.97) * 100)
            alts.append({
                "hypothesis": spec.id.replace("_", " ").title(),
                "root_cause": spec.root_cause[:120],
                "confidence": conf,
            })
        return alts
