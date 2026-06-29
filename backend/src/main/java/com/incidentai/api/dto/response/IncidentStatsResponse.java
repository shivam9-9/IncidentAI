package com.incidentai.api.dto.response;

public record IncidentStatsResponse(
        long total,
        long open,
        long investigating,
        long critical,
        long resolved
) {}
