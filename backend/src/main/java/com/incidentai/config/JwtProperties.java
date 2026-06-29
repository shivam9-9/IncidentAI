package com.incidentai.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "incidentai.security.jwt")
public record JwtProperties(String secret, long expirationMs) {}
