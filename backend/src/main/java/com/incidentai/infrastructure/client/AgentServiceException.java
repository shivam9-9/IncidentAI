package com.incidentai.infrastructure.client;

public class AgentServiceException extends RuntimeException {

    public AgentServiceException(String message) {
        super(message);
    }

    public AgentServiceException(String message, Throwable cause) {
        super(message, cause);
    }
}
