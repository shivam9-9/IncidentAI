package com.incidentai.infrastructure.audit;

import com.incidentai.domain.entity.AuditLog;
import com.incidentai.domain.repository.AuditLogRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import jakarta.servlet.http.HttpServletRequest;
import org.aspectj.lang.ProceedingJoinPoint;
import org.aspectj.lang.annotation.Around;
import org.aspectj.lang.annotation.Aspect;
import org.aspectj.lang.reflect.MethodSignature;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.expression.MethodBasedEvaluationContext;
import org.springframework.core.DefaultParameterNameDiscoverer;
import org.springframework.expression.ExpressionParser;
import org.springframework.expression.spel.standard.SpelExpressionParser;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.Map;

/**
 * AOP aspect that intercepts {@link AuditAction}-annotated methods and
 * persists an {@link AuditLog} record for every invocation.
 *
 * Captures: tenant, user, action, resource, outcome, duration, IP, path.
 */
@Aspect
@Component
public class AuditAspect {

    private static final Logger log = LoggerFactory.getLogger(AuditAspect.class);

    private final AuditLogRepository auditLogRepository;
    private final ExpressionParser spel = new SpelExpressionParser();
    private final DefaultParameterNameDiscoverer nameDiscoverer = new DefaultParameterNameDiscoverer();

    public AuditAspect(AuditLogRepository auditLogRepository) {
        this.auditLogRepository = auditLogRepository;
    }

    @Around("@annotation(auditAction)")
    public Object audit(ProceedingJoinPoint pjp, AuditAction auditAction) throws Throwable {
        long start = System.currentTimeMillis();
        AuditLog entry = new AuditLog();
        entry.setAction(auditAction.action());
        entry.setResourceType(auditAction.resourceType().isEmpty() ? null : auditAction.resourceType());
        entry.setTenantId(TenantContext.get());

        // ── Resolve resource ID via SpEL ──────────────────────────────────────
        if (!auditAction.resourceIdExpr().isEmpty()) {
            try {
                Method method = ((MethodSignature) pjp.getSignature()).getMethod();
                var ctx = new MethodBasedEvaluationContext(
                        pjp.getTarget(), method, pjp.getArgs(), nameDiscoverer);
                Object resId = spel.parseExpression(auditAction.resourceIdExpr()).getValue(ctx);
                entry.setResourceId(resId != null ? resId.toString() : null);
            } catch (Exception ex) {
                log.debug("SpEL resourceId resolution failed: {}", ex.getMessage());
            }
        }

        // ── Resolve user from SecurityContext ─────────────────────────────────
        try {
            var auth = SecurityContextHolder.getContext().getAuthentication();
            if (auth != null && auth.isAuthenticated()) {
                entry.setUserEmail(auth.getName());
            }
        } catch (Exception ignored) {}

        // ── Capture HTTP request context ──────────────────────────────────────
        try {
            var attrs = (ServletRequestAttributes) RequestContextHolder.getRequestAttributes();
            if (attrs != null) {
                HttpServletRequest req = attrs.getRequest();
                entry.setIpAddress(resolveClientIp(req));
                entry.setUserAgent(truncate(req.getHeader("User-Agent"), 500));
                entry.setRequestPath(truncate(req.getRequestURI(), 1000));
            }
        } catch (Exception ignored) {}

        // ── Capture method args if requested ──────────────────────────────────
        if (auditAction.captureArgs() && pjp.getArgs().length > 0) {
            Map<String, Object> details = new HashMap<>();
            Method method = ((MethodSignature) pjp.getSignature()).getMethod();
            String[] paramNames = nameDiscoverer.getParameterNames(method);
            Object[] args = pjp.getArgs();
            for (int i = 0; i < args.length; i++) {
                String name = (paramNames != null && i < paramNames.length) ? paramNames[i] : "arg" + i;
                details.put(name, args[i] != null ? args[i].toString() : null);
            }
            entry.setDetails(details);
        }

        // ── Proceed and capture outcome ───────────────────────────────────────
        try {
            Object result = pjp.proceed();
            entry.setOutcome("SUCCESS");
            return result;
        } catch (Throwable t) {
            entry.setOutcome("FAILURE");
            Map<String, Object> details = entry.getDetails() != null
                    ? new HashMap<>(entry.getDetails()) : new HashMap<>();
            details.put("error", t.getMessage());
            entry.setDetails(details);
            throw t;
        } finally {
            entry.setDurationMs(System.currentTimeMillis() - start);
            try {
                auditLogRepository.save(entry);
            } catch (Exception ex) {
                log.warn("Failed to persist audit log for action {}: {}", auditAction.action(), ex.getMessage());
            }
        }
    }

    private String resolveClientIp(HttpServletRequest req) {
        String xff = req.getHeader("X-Forwarded-For");
        if (xff != null && !xff.isBlank()) {
            return xff.split(",")[0].trim();
        }
        return req.getRemoteAddr();
    }

    private String truncate(String s, int maxLen) {
        if (s == null) return null;
        return s.length() <= maxLen ? s : s.substring(0, maxLen);
    }
}
