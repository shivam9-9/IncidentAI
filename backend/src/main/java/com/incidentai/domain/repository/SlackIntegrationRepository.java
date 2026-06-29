package com.incidentai.domain.repository;

import com.incidentai.domain.entity.SlackIntegration;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;
import java.util.UUID;

public interface SlackIntegrationRepository extends JpaRepository<SlackIntegration, UUID> {
    Optional<SlackIntegration> findByTenantId(UUID tenantId);
    Optional<SlackIntegration> findByTenantIdAndEnabledTrue(UUID tenantId);
}
