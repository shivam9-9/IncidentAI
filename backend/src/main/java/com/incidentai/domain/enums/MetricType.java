package com.incidentai.domain.enums;

/**
 * Canonical metric types supported by the platform.
 * Each type carries its natural display unit.
 */
public enum MetricType {

    CPU_USAGE     ("%",     "CPU Usage",       "Percentage of CPU cores in use"),
    MEMORY_USAGE  ("%",     "Memory Usage",    "Percentage of heap/RAM in use"),
    RESPONSE_TIME ("ms",    "Response Time",   "End-to-end HTTP latency in milliseconds"),
    ERROR_RATE    ("%",     "Error Rate",      "Percentage of requests that returned 5xx"),
    THROUGHPUT    ("req/s", "Throughput",      "Successful requests per second");

    private final String unit;
    private final String label;
    private final String description;

    MetricType(String unit, String label, String description) {
        this.unit        = unit;
        this.label       = label;
        this.description = description;
    }

    public String getUnit()        { return unit; }
    public String getLabel()       { return label; }
    public String getDescription() { return description; }
}
