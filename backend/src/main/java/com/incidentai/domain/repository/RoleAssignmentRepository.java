package com.incidentai.domain.repository;

import com.incidentai.domain.entity.RoleAssignment;
import com.incidentai.domain.enums.TenantRole;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface RoleAssignmentRepository extends JpaRepository<RoleAssignment, UUID> {

    List<RoleAssignment> findByTenantIdAndUserIdAndActiveTrue(UUID tenantId, UUID userId);

    List<RoleAssignment> findByTenantIdAndActiveTrue(UUID tenantId);

    Optional<RoleAssignment> findByTenantIdAndUserIdAndRole(UUID tenantId, UUID userId, TenantRole role);

    boolean existsByTenantIdAndUserIdAndRoleAndActiveTrue(UUID tenantId, UUID userId, TenantRole role);

    void deleteByTenantIdAndUserId(UUID tenantId, UUID userId);
}
