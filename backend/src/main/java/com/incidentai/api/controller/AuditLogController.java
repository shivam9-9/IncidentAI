package com.incidentai.api.controller;

import com.incidentai.domain.entity.AuditLog;
import com.incidentai.domain.repository.AuditLogRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.*;

import java.time.Instant;
import java.util.UUID;

@RestController
@RequestMapping("/v1/audit-logs")
@Tag(name = "Audit Logs", description = "Immutable audit trail of all actions")
public class AuditLogController {

    private final AuditLogRepository auditLogRepo;

    public AuditLogController(AuditLogRepository auditLogRepo) {
        this.auditLogRepo = auditLogRepo;
    }

    @GetMapping
    @Operation(summary = "Search audit logs for the current tenant")
    public Page<AuditLog> search(
            @RequestParam(required = false) String action,
            @RequestParam(required = false) UUID userId,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant to,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "25") int size) {

        UUID tenantId = TenantContext.get();
        var pageable = PageRequest.of(page, Math.min(size, 100), Sort.by("createdAt").descending());
        return auditLogRepo.search(tenantId, action, userId, from, to, pageable);
    }

    @GetMapping("/{id}")
    public AuditLog getById(@PathVariable UUID id) {
        return auditLogRepo.findById(id).orElseThrow();
    }

    @GetMapping("/stats")
    @Operation(summary = "Audit log stats for current tenant (last 24h)")
    public java.util.Map<String, Object> stats() {
        UUID tenantId = TenantContext.get();
        Instant since = Instant.now().minusSeconds(86400);
        long count = auditLogRepo.countByTenantIdAndCreatedAtAfter(tenantId, since);
        return java.util.Map.of("last24hCount", count, "tenantId", tenantId.toString());
    }
}
