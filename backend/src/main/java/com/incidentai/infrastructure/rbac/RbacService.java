package com.incidentai.infrastructure.rbac;

import com.incidentai.domain.entity.RoleAssignment;
import com.incidentai.domain.enums.TenantRole;
import com.incidentai.domain.repository.RoleAssignmentRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;

/**
 * Resolves tenant-scoped RBAC permissions.
 *
 * The service is intended to be called from:
 * - Spring's {@code @PreAuthorize} expressions via {@code @rbacService}
 * - Application logic for role-gated features
 *
 * Example Spring Security usage:
 * <pre>{@code
 *   @PreAuthorize("@rbacService.hasRole(#userId, 'INCIDENT_MANAGER')")
 *   public void createIncident(...) {}
 * }</pre>
 */
@Service("rbacService")
public class RbacService {

    private final RoleAssignmentRepository roleRepo;

    public RbacService(RoleAssignmentRepository roleRepo) {
        this.roleRepo = roleRepo;
    }

    // ── Role checks ───────────────────────────────────────────────────────────

    public boolean hasRole(UUID userId, String roleName) {
        try {
            TenantRole role = TenantRole.valueOf(roleName);
            return roleRepo.existsByTenantIdAndUserIdAndRoleAndActiveTrue(
                    TenantContext.get(), userId, role);
        } catch (IllegalArgumentException e) {
            return false;
        }
    }

    public boolean hasRole(UUID userId, TenantRole role) {
        return roleRepo.existsByTenantIdAndUserIdAndRoleAndActiveTrue(
                TenantContext.get(), userId, role);
    }

    public boolean hasAnyRole(UUID userId, TenantRole... roles) {
        UUID tenantId = TenantContext.get();
        for (TenantRole role : roles) {
            if (roleRepo.existsByTenantIdAndUserIdAndRoleAndActiveTrue(tenantId, userId, role)) {
                return true;
            }
        }
        return false;
    }

    public boolean canApproveRca(UUID userId) {
        return hasAnyRole(userId, TenantRole.TENANT_ADMIN, TenantRole.APPROVER);
    }

    public boolean canRunInvestigation(UUID userId) {
        return hasAnyRole(userId, TenantRole.TENANT_ADMIN, TenantRole.INCIDENT_MANAGER, TenantRole.INVESTIGATOR);
    }

    public boolean canManageTenant(UUID userId) {
        return hasRole(userId, TenantRole.TENANT_ADMIN);
    }

    // ── Role retrieval ────────────────────────────────────────────────────────

    public Set<TenantRole> getRoles(UUID userId) {
        return roleRepo.findByTenantIdAndUserIdAndActiveTrue(TenantContext.get(), userId)
                .stream()
                .filter(RoleAssignment::isEffective)
                .map(RoleAssignment::getRole)
                .collect(Collectors.toSet());
    }

    public List<RoleAssignment> listTenantRoles() {
        return roleRepo.findByTenantIdAndActiveTrue(TenantContext.get());
    }

    // ── Role management ───────────────────────────────────────────────────────

    @Transactional
    public RoleAssignment grantRole(UUID userId, TenantRole role, UUID grantedBy) {
        UUID tenantId = TenantContext.get();
        return roleRepo.findByTenantIdAndUserIdAndRole(tenantId, userId, role)
                .map(existing -> {
                    existing.setActive(true);
                    return roleRepo.save(existing);
                })
                .orElseGet(() -> {
                    var ra = new RoleAssignment();
                    ra.setTenantId(tenantId);
                    ra.setUserId(userId);
                    ra.setRole(role);
                    ra.setGrantedBy(grantedBy);
                    ra.setActive(true);
                    return roleRepo.save(ra);
                });
    }

    @Transactional
    public void revokeRole(UUID userId, TenantRole role) {
        UUID tenantId = TenantContext.get();
        roleRepo.findByTenantIdAndUserIdAndRole(tenantId, userId, role)
                .ifPresent(ra -> {
                    ra.setActive(false);
                    roleRepo.save(ra);
                });
    }
}
