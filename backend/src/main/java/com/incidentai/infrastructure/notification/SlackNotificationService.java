package com.incidentai.infrastructure.notification;

import com.incidentai.domain.entity.SlackIntegration;
import com.incidentai.domain.repository.SlackIntegrationRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;

import java.time.Duration;
import java.util.Map;
import java.util.UUID;

/**
 * Sends formatted Slack messages via incoming webhooks.
 *
 * Message format follows Slack's Block Kit for rich formatting.
 * Tenant's Slack integration is looked up by the current {@link TenantContext}.
 */
@Service
public class SlackNotificationService {

    private static final Logger log = LoggerFactory.getLogger(SlackNotificationService.class);
    private static final Duration TIMEOUT = Duration.ofSeconds(10);

    private final SlackIntegrationRepository slackRepo;
    private final WebClient webClient;

    public SlackNotificationService(
            SlackIntegrationRepository slackRepo,
            WebClient.Builder webClientBuilder) {
        this.slackRepo  = slackRepo;
        this.webClient  = webClientBuilder.build();
    }

    public void sendIncidentAlert(String title, String severity, String description,
                                  String investigationId, String serviceNme) {
        sendForCurrentTenant(severity,
                buildIncidentPayload(title, severity, description, investigationId, serviceNme));
    }

    public void sendInvestigationComplete(String investigationId, String rootCause,
                                          double confidence, String severity) {
        sendForCurrentTenant(severity,
                buildRcaPayload(investigationId, rootCause, confidence, severity));
    }

    public void sendApprovalRequired(String investigationId, String rootCause, double confidence) {
        sendForCurrentTenant("HIGH",
                buildApprovalPayload(investigationId, rootCause, confidence));
    }

    public void sendCustomMessage(UUID tenantId, String text) {
        slackRepo.findByTenantIdAndEnabledTrue(tenantId).ifPresent(cfg ->
                postToWebhook(cfg.getWebhookUrl(), cfg.getBotName(), cfg.getIconEmoji(),
                        Map.of("text", text)));
    }

    // ── Internal ──────────────────────────────────────────────────────────────

    private void sendForCurrentTenant(String severity, Map<String, Object> payload) {
        slackRepo.findByTenantIdAndEnabledTrue(TenantContext.get())
                .filter(cfg -> shouldNotify(cfg, severity))
                .ifPresent(cfg ->
                        postToWebhook(cfg.getWebhookUrl(), cfg.getBotName(), cfg.getIconEmoji(), payload));
    }

    private boolean shouldNotify(SlackIntegration cfg, String severity) {
        return cfg.getNotifyOn() != null && cfg.getNotifyOn().contains(severity);
    }

    private void postToWebhook(String webhookUrl, String botName, String iconEmoji,
                                Map<String, Object> payload) {
        try {
            webClient.post()
                    .uri(webhookUrl)
                    .bodyValue(payload)
                    .retrieve()
                    .toBodilessEntity()
                    .timeout(TIMEOUT)
                    .subscribe(
                            r  -> log.info("Slack webhook delivered (status={})", r.getStatusCode()),
                            ex -> log.warn("Slack webhook failed: {}", ex.getMessage())
                    );
        } catch (Exception ex) {
            log.warn("Failed to send Slack notification: {}", ex.getMessage());
        }
    }

    // ── Payload builders ──────────────────────────────────────────────────────

    private Map<String, Object> buildIncidentPayload(String title, String severity,
            String description, String investigationId, String service) {
        String emoji = severityEmoji(severity);
        return Map.of(
                "text", emoji + " *New " + severity + " Incident: " + title + "*",
                "blocks", java.util.List.of(
                        headerBlock(emoji + " " + severity + " Incident: " + title),
                        divider(),
                        sectionBlock("*Service:* " + service + "\n*Description:* " + truncate(description, 300)),
                        sectionBlock("*Investigation ID:* `" + investigationId + "`"),
                        divider(),
                        contextBlock("IncidentAI • Automated Alert")
                )
        );
    }

    private Map<String, Object> buildRcaPayload(String investigationId, String rootCause,
            double confidence, String severity) {
        return Map.of(
                "text", ":white_check_mark: Investigation Complete",
                "blocks", java.util.List.of(
                        headerBlock(":white_check_mark: Investigation Complete"),
                        divider(),
                        sectionBlock("*Root Cause:* " + truncate(rootCause, 400)),
                        sectionBlock("*Confidence:* " + String.format("%.0f%%", confidence * 100)
                                + " | *Severity:* " + severity
                                + " | *Investigation:* `" + investigationId + "`"),
                        divider(),
                        contextBlock("IncidentAI RCA • Review the full report in the dashboard")
                )
        );
    }

    private Map<String, Object> buildApprovalPayload(String investigationId, String rootCause, double confidence) {
        return Map.of(
                "text", ":eyes: Human Approval Required",
                "blocks", java.util.List.of(
                        headerBlock(":eyes: Human Review Required"),
                        divider(),
                        sectionBlock("*Root Cause Hypothesis:*\n" + truncate(rootCause, 400)),
                        sectionBlock("*Confidence:* " + String.format("%.0f%%", confidence * 100)
                                + " | *Investigation:* `" + investigationId + "`"),
                        sectionBlock(":point_right: Please review and approve/reject in the IncidentAI dashboard."),
                        contextBlock("IncidentAI • Approval Required")
                )
        );
    }

    private Map<String, Object> headerBlock(String text) {
        return Map.of("type", "header", "text", Map.of("type", "plain_text", "text", truncate(text, 150)));
    }

    private Map<String, Object> sectionBlock(String text) {
        return Map.of("type", "section", "text", Map.of("type", "mrkdwn", "text", truncate(text, 3000)));
    }

    private Map<String, Object> contextBlock(String text) {
        return Map.of("type", "context",
                "elements", java.util.List.of(Map.of("type", "mrkdwn", "text", text)));
    }

    private Map<String, Object> divider() {
        return Map.of("type", "divider");
    }

    private String severityEmoji(String severity) {
        return switch (severity.toUpperCase()) {
            case "CRITICAL" -> ":rotating_light:";
            case "HIGH"     -> ":red_circle:";
            case "MEDIUM"   -> ":large_yellow_circle:";
            default         -> ":large_blue_circle:";
        };
    }

    private String truncate(String s, int max) {
        if (s == null) return "";
        return s.length() <= max ? s : s.substring(0, max) + "…";
    }
}
