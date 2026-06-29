package com.incidentai.api.controller;

import com.incidentai.domain.entity.EmailAlertConfig;
import com.incidentai.domain.repository.EmailAlertConfigRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import com.incidentai.infrastructure.notification.EmailNotificationService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/v1/integrations/email")
@Tag(name = "Email Alerts", description = "Configure email alert settings")
public class EmailAlertController {

    private final EmailAlertConfigRepository emailCfgRepo;
    private final EmailNotificationService emailService;

    public EmailAlertController(
            EmailAlertConfigRepository emailCfgRepo,
            EmailNotificationService emailService) {
        this.emailCfgRepo = emailCfgRepo;
        this.emailService = emailService;
    }

    @GetMapping
    @Operation(summary = "Get email alert config for current tenant")
    public ResponseEntity<EmailAlertConfig> get() {
        return emailCfgRepo.findByTenantId(TenantContext.get())
                .map(ResponseEntity::ok)
                .orElse(ResponseEntity.notFound().build());
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Create or update email alert configuration")
    public EmailAlertConfig upsert(@Valid @RequestBody EmailConfigRequest req) {
        var tenantId = TenantContext.get();
        var cfg = emailCfgRepo.findByTenantId(tenantId).orElseGet(EmailAlertConfig::new);
        cfg.setTenantId(tenantId);
        cfg.setEnabled(req.enabled() != null ? req.enabled() : true);
        if (req.fromAddress() != null)          cfg.setFromAddress(req.fromAddress());
        if (req.replyTo() != null)              cfg.setReplyTo(req.replyTo());
        if (req.notifyOn() != null)             cfg.setNotifyOn(req.notifyOn());
        if (req.recipients() != null)           cfg.setRecipients(req.recipients());
        if (req.includeRca() != null)           cfg.setIncludeRca(req.includeRca());
        if (req.includeRecommendations() != null) cfg.setIncludeRecommendations(req.includeRecommendations());
        return emailCfgRepo.save(cfg);
    }

    @PatchMapping("/toggle")
    public EmailAlertConfig toggle(@RequestParam boolean enabled) {
        var cfg = emailCfgRepo.findByTenantId(TenantContext.get()).orElseThrow();
        cfg.setEnabled(enabled);
        return emailCfgRepo.save(cfg);
    }

    @PostMapping("/test")
    @Operation(summary = "Send a test email to configured recipients")
    public Map<String, String> test() {
        emailService.sendIncidentAlert("Test Incident", "HIGH",
                "This is a test email from IncidentAI.", "test-service");
        return Map.of("status", "queued", "message", "Test email queued for delivery");
    }

    public record EmailConfigRequest(
            Boolean enabled,
            String fromAddress,
            String replyTo,
            List<String> notifyOn,
            List<String> recipients,
            Boolean includeRca,
            Boolean includeRecommendations
    ) {}
}
