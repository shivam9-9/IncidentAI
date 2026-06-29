package com.incidentai.infrastructure.audit;

import java.lang.annotation.*;

/**
 * Marks a service or controller method for automatic audit logging.
 *
 * <pre>{@code
 * @AuditAction(action = "INVESTIGATION_STARTED", resourceType = "INVESTIGATION")
 * public Investigation startInvestigation(UUID incidentId) { ... }
 * }</pre>
 *
 * The {@link AuditAspect} intercepts all annotated methods and persists an
 * {@link com.incidentai.domain.entity.AuditLog} record on every invocation.
 */
@Target({ElementType.METHOD})
@Retention(RetentionPolicy.RUNTIME)
@Documented
public @interface AuditAction {
    /** Action key — e.g. INCIDENT_CREATED, INVESTIGATION_STARTED. */
    String action();
    /** Resource type — e.g. INCIDENT, INVESTIGATION, USER. */
    String resourceType() default "";
    /** SpEL expression resolving the resource ID from method args, e.g. "#id". */
    String resourceIdExpr() default "";
    /** Whether to capture method arguments in audit details. */
    boolean captureArgs() default false;
}
