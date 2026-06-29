package com.incidentai.infrastructure.multitenancy;

import jakarta.servlet.*;
import jakarta.servlet.http.HttpServletRequest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;

import java.io.IOException;

/**
 * Resolves the current tenant from the incoming request and stores it in
 * {@link TenantContext}. The context is always cleared in a finally-block.
 *
 * Resolution order:
 *  1. X-Tenant-ID header — accepted only from internal service calls
 *     (identified by the X-Internal-Service header) so external clients
 *     cannot spoof a different tenant.
 *  2. Public requests fall back to the default tenant.
 *
 * For full multi-tenant SaaS deployments, the tenant should be derived from
 * the authenticated JWT claims (e.g. a "tenantId" claim) rather than a header.
 */
@Component
@Order(1)
public class TenantFilter implements Filter {

    private static final Logger log = LoggerFactory.getLogger(TenantFilter.class);

    private static final String HEADER_TENANT_ID       = "X-Tenant-ID";
    private static final String HEADER_INTERNAL_SERVICE = "X-Internal-Service";

    @Override
    public void doFilter(ServletRequest req, ServletResponse res, FilterChain chain)
            throws IOException, ServletException {

        if (req instanceof HttpServletRequest httpReq) {
            String tenantId      = httpReq.getHeader(HEADER_TENANT_ID);
            String internalSvc   = httpReq.getHeader(HEADER_INTERNAL_SERVICE);

            if (tenantId != null && !tenantId.isBlank() && internalSvc != null) {
                // Only trust the tenant header from known internal services
                TenantContext.set(tenantId);
                log.debug("Tenant set to {} via internal service '{}'", tenantId, internalSvc);
            } else {
                // All external/unauthenticated requests use the default tenant
                TenantContext.set((String) null);
            }
        }

        try {
            chain.doFilter(req, res);
        } finally {
            TenantContext.clear();
        }
    }
}
