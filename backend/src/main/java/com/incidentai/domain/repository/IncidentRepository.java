package com.incidentai.domain.repository;

import com.incidentai.domain.entity.Incident;
import com.incidentai.domain.enums.IncidentSeverity;
import com.incidentai.domain.enums.IncidentStatus;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.stereotype.Repository;

import java.util.UUID;

@Repository
public interface IncidentRepository extends JpaRepository<Incident, UUID> {

    Page<Incident> findByStatus(IncidentStatus status, Pageable pageable);

    Page<Incident> findBySeverity(IncidentSeverity severity, Pageable pageable);

    Page<Incident> findByStatusAndSeverity(IncidentStatus status, IncidentSeverity severity, Pageable pageable);

    long countByStatus(IncidentStatus status);

    long countBySeverity(IncidentSeverity severity);

    @Query("SELECT COUNT(i) FROM Incident i WHERE i.severity = 'CRITICAL' AND i.status NOT IN ('RESOLVED', 'CLOSED')")
    long countActiveCritical();
}
