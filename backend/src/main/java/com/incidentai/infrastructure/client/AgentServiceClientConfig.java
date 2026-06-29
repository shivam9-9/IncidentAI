package com.incidentai.infrastructure.client;

import com.incidentai.config.AgentServiceProperties;
import org.springframework.boot.web.client.RestClientBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatusCode;
import org.springframework.web.client.RestClient;

import java.time.Duration;

@Configuration
public class AgentServiceClientConfig {

    @Bean
    public RestClient agentServiceRestClient(AgentServiceProperties properties) {
        return RestClient.builder()
                .baseUrl(properties.baseUrl())
                .requestInterceptor((request, body, execution) -> {
                    // Add internal service token for future service-to-service auth
                    request.getHeaders().add("X-Internal-Service", "incident-backend");
                    return execution.execute(request, body);
                })
                .defaultStatusHandler(HttpStatusCode::is5xxServerError, (req, res) -> {
                    throw new AgentServiceException("Agent service returned " + res.getStatusCode());
                })
                .build();
    }
}
