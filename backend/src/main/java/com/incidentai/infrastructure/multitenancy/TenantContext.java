package com.incidentai.infrastructure.multitenancy;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.UUID;

/**
 * Thread-local holder for the current tenant's ID.
 *
 * Set by {@link TenantFilter} at the start of each HTTP request and cleared
 * in a finally-block to prevent tenant leakage between requests.
 *
 * Usage:
 *   UUID tid = TenantContext.get();       // read
 *   TenantContext.set(tenantId);          // write (filter only)
 *   TenantContext.clear();                // cleanup (filter finally-block)
 */
public final class TenantContext {

    private static final Logger log = LoggerFactory.getLogger(TenantContext.class);

    /** Default tenant ID — used as fallback when no X-Tenant-ID header is present. */
    public static final UUID DEFAULT_TENANT_ID =
            UUID.fromString("00000000-0000-0000-0000-000000000001");

    private static final ThreadLocal<UUID> CURRENT = ThreadLocal.withInitial(() -> DEFAULT_TENANT_ID);

    private TenantContext() {}

    public static UUID get() {
        return CURRENT.get();
    }

    public static void set(UUID tenantId) {
        CURRENT.set(tenantId != null ? tenantId : DEFAULT_TENANT_ID);
    }

    public static void set(String tenantId) {
        if (tenantId == null || tenantId.isBlank()) {
            CURRENT.set(DEFAULT_TENANT_ID);
            return;
        }
        try {
            CURRENT.set(UUID.fromString(tenantId));
        } catch (IllegalArgumentException ex) {
            log.warn("Invalid tenant ID header value {}, falling back to default", tenantId);
            CURRENT.set(DEFAULT_TENANT_ID);
        }
    }

    public static void clear() {
        CURRENT.remove();
    }
}
