package com.incidentai.domain.repository;

import com.incidentai.domain.entity.LogEntry;
import com.incidentai.domain.enums.LogLevel;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

@Repository
public interface LogEntryRepository extends JpaRepository<LogEntry, UUID> {

    /**
     * Flexible search supporting any combination of filters.
     * All parameters are optional — pass null to skip a filter.
     */
    @Query("""
            SELECT l FROM LogEntry l
            WHERE (:serviceName IS NULL OR l.serviceName = :serviceName)
              AND (:level       IS NULL OR l.level = :level)
              AND (:requestId   IS NULL OR l.requestId = :requestId)
              AND (:traceId     IS NULL OR l.traceId = :traceId)
              AND (:start       IS NULL OR l.timestamp >= :start)
              AND (:end         IS NULL OR l.timestamp <= :end)
              AND (:keyword     IS NULL OR LOWER(l.message) LIKE LOWER(CONCAT('%', :keyword, '%')))
            ORDER BY l.timestamp DESC
            """)
    Page<LogEntry> search(
            @Param("serviceName") String serviceName,
            @Param("level")       LogLevel level,
            @Param("requestId")   String requestId,
            @Param("traceId")     String traceId,
            @Param("start")       Instant start,
            @Param("end")         Instant end,
            @Param("keyword")     String keyword,
            Pageable pageable);

    @Query("SELECT DISTINCT l.serviceName FROM LogEntry l ORDER BY l.serviceName ASC")
    List<String> findDistinctServiceNames();

    long countByLevel(LogLevel level);
}
