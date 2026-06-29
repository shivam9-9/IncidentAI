package com.incidentai.api.dto.response;

import java.time.Instant;

/** A single (timestamp, value) point used for trend charts. */
public record MetricTimePoint(Instant timestamp, Double value) {}
