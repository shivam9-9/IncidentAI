package com.incidentai.api.controller;

import com.incidentai.domain.entity.RoleAssignment;
import com.incidentai.domain.enums.TenantRole;
import com.incidentai.infrastructure.rbac.RbacService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Set;
import java.util.UUID;

@RestController
@RequestMapping("/v1/rbac")
@Tag(name = "RBAC", description = "Role-Based Access Control — manage per-tenant user roles")
public class RbacController {

    private final RbacService rbacService;

    public RbacController(RbacService rbacService) {
        this.rbacService = rbacService;
    }

    @GetMapping("/roles")
    @Operation(summary = "List all role assignments for current tenant")
    public List<RoleAssignment> listRoles() {
        return rbacService.listTenantRoles();
    }

    @GetMapping("/roles/user/{userId}")
    @Operation(summary = "Get roles for a specific user in current tenant")
    public Set<TenantRole> getUserRoles(@PathVariable UUID userId) {
        return rbacService.getRoles(userId);
    }

    @PostMapping("/roles/grant")
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Grant a role to a user in the current tenant")
    public RoleAssignment grantRole(@Valid @RequestBody GrantRoleRequest req) {
        return rbacService.grantRole(req.userId(), req.role(), req.grantedBy());
    }

    @DeleteMapping("/roles/revoke")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Operation(summary = "Revoke a role from a user in the current tenant")
    public void revokeRole(@Valid @RequestBody RevokeRoleRequest req) {
        rbacService.revokeRole(req.userId(), req.role());
    }

    @GetMapping("/check/{userId}/{role}")
    @Operation(summary = "Check if a user has a specific role in the current tenant")
    public java.util.Map<String, Object> checkRole(
            @PathVariable UUID userId,
            @PathVariable String role) {
        boolean hasRole = rbacService.hasRole(userId, role);
        return java.util.Map.of("userId", userId, "role", role, "hasRole", hasRole);
    }

    public record GrantRoleRequest(
            @NotNull UUID userId,
            @NotNull TenantRole role,
            UUID grantedBy) {}

    public record RevokeRoleRequest(
            @NotNull UUID userId,
            @NotNull TenantRole role) {}
}
