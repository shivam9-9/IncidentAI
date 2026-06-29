package com.incidentai.application.service;

import java.util.UUID;

public interface AgentOrchestrationService {

    void triggerInvestigation(UUID investigationId);

    void pollInvestigationStatus(UUID investigationId);
}
