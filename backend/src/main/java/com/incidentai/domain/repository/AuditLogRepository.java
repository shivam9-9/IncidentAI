package com.incidentai.domain.repository;

import com.incidentai.domain.entity.AuditLog;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.UUID;

public interface AuditLogRepository extends JpaRepository<AuditLog, UUID> {

    Page<AuditLog> findByTenantIdOrderByCreatedAtDesc(UUID tenantId, Pageable pageable);

    Page<AuditLog> findByTenantIdAndUserIdOrderByCreatedAtDesc(UUID tenantId, UUID userId, Pageable pageable);

    Page<AuditLog> findByTenantIdAndActionOrderByCreatedAtDesc(UUID tenantId, String action, Pageable pageable);

    @Query("""
        SELECT a FROM AuditLog a
        WHERE a.tenantId = :tenantId
          AND (:action IS NULL OR a.action = :action)
          AND (:userId IS NULL OR a.userId = :userId)
          AND (:from IS NULL OR a.createdAt >= :from)
          AND (:to IS NULL OR a.createdAt <= :to)
        ORDER BY a.createdAt DESC
        """)
    Page<AuditLog> search(
            @Param("tenantId") UUID tenantId,
            @Param("action")   String action,
            @Param("userId")   UUID userId,
            @Param("from")     Instant from,
            @Param("to")       Instant to,
            Pageable pageable
    );

    long countByTenantIdAndCreatedAtAfter(UUID tenantId, Instant after);
}
