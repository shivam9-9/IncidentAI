package com.incidentai.domain.enums;

/**
 * Tenant-scoped RBAC roles (separate from the legacy global {@link UserRole}).
 * Each user may have a different role per tenant.
 */
public enum TenantRole {
    /** Full tenant administration — manage users, integrations, settings. */
    TENANT_ADMIN,
    /** Create and manage incidents; trigger investigations. */
    INCIDENT_MANAGER,
    /** Run investigations and view all results. */
    INVESTIGATOR,
    /** Review and approve/reject RCA reports at the human-approval gate. */
    APPROVER,
    /** Read-only access to incidents, investigations, and reports. */
    VIEWER;

    public boolean canApproveRca() {
        return this == TENANT_ADMIN || this == APPROVER;
    }

    public boolean canManageIncidents() {
        return this == TENANT_ADMIN || this == INCIDENT_MANAGER;
    }

    public boolean canRunInvestigation() {
        return this == TENANT_ADMIN || this == INCIDENT_MANAGER || this == INVESTIGATOR;
    }

    public boolean canManageTenant() {
        return this == TENANT_ADMIN;
    }
}
