package com.incidentai.config;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

@Configuration
@EnableConfigurationProperties({JwtProperties.class, AgentServiceProperties.class, CorsProperties.class})
public class ApplicationConfig {}
