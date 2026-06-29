package com.incidentai.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "incidentai.agent-service")
public record AgentServiceProperties(String baseUrl) {}
