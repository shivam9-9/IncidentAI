package com.incidentai.api.controller;

import com.incidentai.domain.entity.Tenant;
import com.incidentai.domain.repository.TenantRepository;
import com.incidentai.infrastructure.audit.AuditAction;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/v1/tenants")
@Tag(name = "Tenants", description = "Multi-tenant management")
public class TenantController {

    private final TenantRepository tenantRepo;

    public TenantController(TenantRepository tenantRepo) {
        this.tenantRepo = tenantRepo;
    }

    @GetMapping
    @Operation(summary = "List all tenants (super-admin)")
    public List<Tenant> listAll() {
        return tenantRepo.findAll();
    }

    @GetMapping("/{id}")
    public ResponseEntity<Tenant> getById(@PathVariable UUID id) {
        return tenantRepo.findById(id)
                .map(ResponseEntity::ok)
                .orElse(ResponseEntity.notFound().build());
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @AuditAction(action = "TENANT_CREATED", resourceType = "TENANT")
    public Tenant create(@Valid @RequestBody CreateTenantRequest req) {
        if (tenantRepo.existsBySlug(req.slug())) {
            throw new IllegalArgumentException("Slug already in use: " + req.slug());
        }
        var tenant = new Tenant();
        tenant.setName(req.name());
        tenant.setSlug(req.slug());
        tenant.setPlan(req.plan() != null ? req.plan() : "FREE");
        tenant.setMaxUsers(req.maxUsers() > 0 ? req.maxUsers() : 10);
        return tenantRepo.save(tenant);
    }

    @PatchMapping("/{id}/activate")
    @AuditAction(action = "TENANT_ACTIVATED", resourceType = "TENANT", resourceIdExpr = "#id")
    public Tenant activate(@PathVariable UUID id) {
        var t = tenantRepo.findById(id).orElseThrow();
        t.setActive(true);
        return tenantRepo.save(t);
    }

    @PatchMapping("/{id}/deactivate")
    @AuditAction(action = "TENANT_DEACTIVATED", resourceType = "TENANT", resourceIdExpr = "#id")
    public Tenant deactivate(@PathVariable UUID id) {
        var t = tenantRepo.findById(id).orElseThrow();
        t.setActive(false);
        return tenantRepo.save(t);
    }

    public record CreateTenantRequest(
            @NotBlank @Size(max = 255) String name,
            @NotBlank @Size(max = 100) String slug,
            String plan,
            int maxUsers
    ) {}
}
