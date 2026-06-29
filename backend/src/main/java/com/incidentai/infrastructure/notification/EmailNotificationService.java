package com.incidentai.infrastructure.notification;

import com.incidentai.domain.entity.EmailAlertConfig;
import com.incidentai.domain.repository.EmailAlertConfigRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import jakarta.mail.internet.MimeMessage;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.mail.javamail.MimeMessageHelper;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Service;

import java.util.List;

/**
 * Sends HTML email alerts for incident and investigation events.
 *
 * All sends are async to avoid blocking the calling thread.
 * Tenant email configuration (recipients, from-address, filters) is
 * loaded from {@link EmailAlertConfig}.
 */
@Service
public class EmailNotificationService {

    private static final Logger log = LoggerFactory.getLogger(EmailNotificationService.class);

    private final EmailAlertConfigRepository emailCfgRepo;
    private final JavaMailSender mailSender;

    public EmailNotificationService(
            EmailAlertConfigRepository emailCfgRepo,
            JavaMailSender mailSender) {
        this.emailCfgRepo = emailCfgRepo;
        this.mailSender   = mailSender;
    }

    @Async
    public void sendIncidentAlert(String incidentTitle, String severity,
                                   String description, String service) {
        emailCfgRepo.findByTenantIdAndEnabledTrue(TenantContext.get())
                .filter(cfg -> cfg.getNotifyOn().contains(severity))
                .ifPresent(cfg -> sendToAll(cfg,
                        "[IncidentAI] " + severity + " Incident: " + incidentTitle,
                        buildIncidentHtml(incidentTitle, severity, description, service)));
    }

    @Async
    public void sendInvestigationComplete(String investigationId, String incidentTitle,
                                           String rootCause, double confidence,
                                           String severity, List<String> recommendations) {
        emailCfgRepo.findByTenantIdAndEnabledTrue(TenantContext.get())
                .filter(cfg -> cfg.getNotifyOn().contains(severity))
                .ifPresent(cfg -> sendToAll(cfg,
                        "[IncidentAI] Investigation Complete: " + incidentTitle,
                        buildRcaHtml(investigationId, incidentTitle, rootCause,
                                     confidence, severity, recommendations, cfg.isIncludeRecommendations())));
    }

    @Async
    public void sendApprovalRequired(String investigationId, String incidentTitle,
                                      String rootCause, double confidence, String reviewerEmail) {
        try {
            MimeMessage msg = mailSender.createMimeMessage();
            var helper = new MimeMessageHelper(msg, true, "UTF-8");
            helper.setFrom("alerts@incidentai.io");
            helper.setTo(reviewerEmail);
            helper.setSubject("[IncidentAI] ⚠ Approval Required: " + incidentTitle);
            helper.setText(buildApprovalHtml(investigationId, incidentTitle, rootCause, confidence), true);
            mailSender.send(msg);
            log.info("Approval-required email sent to {}", reviewerEmail);
        } catch (Exception ex) {
            log.warn("Failed to send approval email: {}", ex.getMessage());
        }
    }

    // ── Internal helpers ──────────────────────────────────────────────────────

    private void sendToAll(EmailAlertConfig cfg, String subject, String html) {
        if (cfg.getRecipients() == null || cfg.getRecipients().isEmpty()) {
            log.debug("No email recipients configured for tenant {}", cfg.getTenantId());
            return;
        }
        for (String recipient : cfg.getRecipients()) {
            try {
                MimeMessage msg = mailSender.createMimeMessage();
                var helper = new MimeMessageHelper(msg, true, "UTF-8");
                helper.setFrom(cfg.getFromAddress());
                if (cfg.getReplyTo() != null) helper.setReplyTo(cfg.getReplyTo());
                helper.setTo(recipient);
                helper.setSubject(subject);
                helper.setText(html, true);
                mailSender.send(msg);
                log.info("Alert email sent to {}: {}", recipient, subject);
            } catch (Exception ex) {
                log.warn("Failed to send email to {}: {}", recipient, ex.getMessage());
            }
        }
    }

    // ── HTML templates ────────────────────────────────────────────────────────

    private String buildIncidentHtml(String title, String severity, String description, String service) {
        String color = severityColor(severity);
        return """
            <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;">
            <div style="background:%s;color:white;padding:20px;border-radius:8px 8px 0 0;">
              <h2 style="margin:0">⚠ %s Incident Alert</h2>
            </div>
            <div style="padding:24px;border:1px solid #e5e7eb;border-top:none;border-radius:0 0 8px 8px;">
              <h3 style="color:#111827">%s</h3>
              <p><strong>Service:</strong> %s</p>
              <p><strong>Severity:</strong> <span style="color:%s;font-weight:bold">%s</span></p>
              <p><strong>Description:</strong><br>%s</p>
              <hr style="border:none;border-top:1px solid #e5e7eb;margin:16px 0">
              <p style="color:#6b7280;font-size:12px">Sent by IncidentAI • Automated Alert System</p>
            </div></body></html>
            """.formatted(color, severity, escHtml(title), escHtml(service), color, severity, escHtml(description));
    }

    private String buildRcaHtml(String invId, String title, String rootCause,
                                 double confidence, String severity, List<String> recs, boolean includeRecs) {
        String recsHtml = "";
        if (includeRecs && recs != null && !recs.isEmpty()) {
            var sb = new StringBuilder("<h4>Top Recommendations</h4><ul>");
            recs.stream().limit(5).forEach(r -> sb.append("<li>").append(escHtml(r)).append("</li>"));
            sb.append("</ul>");
            recsHtml = sb.toString();
        }
        return """
            <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;">
            <div style="background:#10b981;color:white;padding:20px;border-radius:8px 8px 0 0;">
              <h2 style="margin:0">✅ Investigation Complete</h2>
            </div>
            <div style="padding:24px;border:1px solid #e5e7eb;border-top:none;border-radius:0 0 8px 8px;">
              <h3>%s</h3>
              <p><strong>Investigation ID:</strong> <code>%s</code></p>
              <p><strong>Severity:</strong> %s</p>
              <h4>Root Cause</h4>
              <p style="background:#f9fafb;padding:12px;border-left:4px solid #10b981;border-radius:4px">%s</p>
              <p><strong>Confidence:</strong> %.0f%%</p>
              %s
              <hr style="border:none;border-top:1px solid #e5e7eb;margin:16px 0">
              <p style="color:#6b7280;font-size:12px">Sent by IncidentAI</p>
            </div></body></html>
            """.formatted(escHtml(title), invId, severity, escHtml(rootCause), confidence * 100, recsHtml);
    }

    private String buildApprovalHtml(String invId, String title, String rootCause, double confidence) {
        return """
            <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;">
            <div style="background:#f59e0b;color:white;padding:20px;border-radius:8px 8px 0 0;">
              <h2 style="margin:0">👁 Human Review Required</h2>
            </div>
            <div style="padding:24px;border:1px solid #e5e7eb;border-top:none;border-radius:0 0 8px 8px;">
              <h3>%s</h3>
              <p><strong>Investigation ID:</strong> <code>%s</code></p>
              <h4>Root Cause Hypothesis</h4>
              <p style="background:#fffbeb;padding:12px;border-left:4px solid #f59e0b;border-radius:4px">%s</p>
              <p><strong>Confidence:</strong> %.0f%%</p>
              <p>Please log in to the IncidentAI dashboard to approve or reject this root cause
                 before remediation recommendations are generated.</p>
              <hr style="border:none;border-top:1px solid #e5e7eb;margin:16px 0">
              <p style="color:#6b7280;font-size:12px">Sent by IncidentAI</p>
            </div></body></html>
            """.formatted(escHtml(title), invId, escHtml(rootCause), confidence * 100);
    }

    private String severityColor(String severity) {
        return switch (severity.toUpperCase()) {
            case "CRITICAL" -> "#dc2626";
            case "HIGH"     -> "#ea580c";
            case "MEDIUM"   -> "#d97706";
            default         -> "#2563eb";
        };
    }

    private String escHtml(String s) {
        if (s == null) return "";
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
    }
}
