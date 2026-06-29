package com.incidentai.api.controller;

import com.incidentai.domain.entity.SlackIntegration;
import com.incidentai.domain.repository.SlackIntegrationRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import com.incidentai.infrastructure.notification.SlackNotificationService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/v1/integrations/slack")
@Tag(name = "Slack Integration", description = "Configure Slack webhook notifications")
public class SlackIntegrationController {

    private final SlackIntegrationRepository slackRepo;
    private final SlackNotificationService slackService;

    public SlackIntegrationController(
            SlackIntegrationRepository slackRepo,
            SlackNotificationService slackService) {
        this.slackRepo    = slackRepo;
        this.slackService = slackService;
    }

    @GetMapping
    @Operation(summary = "Get Slack integration for current tenant")
    public ResponseEntity<SlackIntegration> get() {
        return slackRepo.findByTenantId(TenantContext.get())
                .map(ResponseEntity::ok)
                .orElse(ResponseEntity.notFound().build());
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Create or update Slack integration")
    public SlackIntegration upsert(@Valid @RequestBody SlackConfigRequest req) {
        var tenantId = TenantContext.get();
        var integration = slackRepo.findByTenantId(tenantId).orElseGet(SlackIntegration::new);
        integration.setTenantId(tenantId);
        integration.setWebhookUrl(req.webhookUrl());
        integration.setChannel(req.channel());
        if (req.botName() != null)   integration.setBotName(req.botName());
        if (req.iconEmoji() != null) integration.setIconEmoji(req.iconEmoji());
        if (req.notifyOn() != null)  integration.setNotifyOn(req.notifyOn());
        integration.setEnabled(true);
        return slackRepo.save(integration);
    }

    @PatchMapping("/toggle")
    @Operation(summary = "Enable or disable Slack alerts")
    public SlackIntegration toggle(@RequestParam boolean enabled) {
        var integration = slackRepo.findByTenantId(TenantContext.get()).orElseThrow();
        integration.setEnabled(enabled);
        return slackRepo.save(integration);
    }

    @PostMapping("/test")
    @Operation(summary = "Send a test message to Slack")
    public Map<String, String> test() {
        slackService.sendCustomMessage(TenantContext.get(), ":white_check_mark: IncidentAI Slack integration is working!");
        return Map.of("status", "sent", "message", "Test message dispatched");
    }

    @DeleteMapping
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete() {
        slackRepo.findByTenantId(TenantContext.get()).ifPresent(slackRepo::delete);
    }

    public record SlackConfigRequest(
            @NotBlank String webhookUrl,
            String channel,
            String botName,
            String iconEmoji,
            List<String> notifyOn
    ) {}
}
