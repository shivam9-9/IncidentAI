package com.incidentai.domain.repository;

import com.incidentai.domain.entity.Metric;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

@Repository
public interface MetricRepository extends JpaRepository<Metric, UUID> {

    /**
     * Flexible paginated search across all optional filters.
     * All parameters are nullable – pass null to skip a filter.
     */
    @Query("""
            SELECT m FROM Metric m
            WHERE (:serviceName IS NULL OR m.serviceName = :serviceName)
              AND (:metricType  IS NULL OR m.metricType  = :metricType)
              AND (:start       IS NULL OR m.timestamp   >= :start)
              AND (:end         IS NULL OR m.timestamp   <= :end)
            ORDER BY m.timestamp DESC
            """)
    Page<Metric> search(
            @Param("serviceName") String serviceName,
            @Param("metricType")  String metricType,
            @Param("start")       Instant start,
            @Param("end")         Instant end,
            Pageable pageable);

    /**
     * All data points for one (service, metricType) combo in a time window.
     * Returns at most {@code pageable.getPageSize()} points (no offset).
     * Ordered ASC so charts render left-to-right.
     */
    @Query("""
            SELECT m FROM Metric m
            WHERE m.serviceName = :serviceName
              AND m.metricType  = :metricType
              AND (:start IS NULL OR m.timestamp >= :start)
              AND (:end   IS NULL OR m.timestamp <= :end)
            ORDER BY m.timestamp ASC
            """)
    List<Metric> findTimeSeries(
            @Param("serviceName") String serviceName,
            @Param("metricType")  String metricType,
            @Param("start")       Instant start,
            @Param("end")         Instant end,
            Pageable pageable);

    /**
     * Aggregate stats per (serviceName, metricType) in a time window.
     * Returns rows: [serviceName, metricType, min, max, avg, count, lastTimestamp]
     */
    @Query("""
            SELECT m.serviceName, m.metricType,
                   MIN(m.value), MAX(m.value), AVG(m.value), COUNT(m), MAX(m.timestamp)
            FROM Metric m
            WHERE (:serviceName IS NULL OR m.serviceName = :serviceName)
              AND (:start IS NULL OR m.timestamp >= :start)
              AND (:end   IS NULL OR m.timestamp <= :end)
            GROUP BY m.serviceName, m.metricType
            ORDER BY m.serviceName ASC, m.metricType ASC
            """)
    List<Object[]> summarize(
            @Param("serviceName") String serviceName,
            @Param("start")       Instant start,
            @Param("end")         Instant end);

    /** Latest sample for a given (service, type) – for "current value" display. */
    Optional<Metric> findFirstByServiceNameAndMetricTypeOrderByTimestampDesc(
            String serviceName, String metricType);

    @Query("SELECT DISTINCT m.serviceName FROM Metric m ORDER BY m.serviceName ASC")
    List<String> findDistinctServiceNames();

    long countByMetricType(String metricType);
}
