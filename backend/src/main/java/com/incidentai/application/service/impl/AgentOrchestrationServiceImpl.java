package com.incidentai.application.service.impl;

import com.incidentai.application.service.AgentOrchestrationService;
import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class AgentOrchestrationServiceImpl implements AgentOrchestrationService {

    @Override
    public void triggerInvestigation(UUID investigationId) {
        throw new UnsupportedOperationException("Agent orchestration not yet implemented");
    }

    @Override
    public void pollInvestigationStatus(UUID investigationId) {
        throw new UnsupportedOperationException("Investigation polling not yet implemented");
    }
}
