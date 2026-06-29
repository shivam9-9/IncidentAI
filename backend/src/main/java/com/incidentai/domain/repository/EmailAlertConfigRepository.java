package com.incidentai.domain.repository;

import com.incidentai.domain.entity.EmailAlertConfig;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;
import java.util.UUID;

public interface EmailAlertConfigRepository extends JpaRepository<EmailAlertConfig, UUID> {
    Optional<EmailAlertConfig> findByTenantId(UUID tenantId);
    Optional<EmailAlertConfig> findByTenantIdAndEnabledTrue(UUID tenantId);
}
