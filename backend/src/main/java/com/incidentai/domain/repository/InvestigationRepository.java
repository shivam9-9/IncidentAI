package com.incidentai.domain.repository;

import com.incidentai.domain.entity.Investigation;
import com.incidentai.domain.enums.InvestigationStatus;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.UUID;

@Repository
public interface InvestigationRepository extends JpaRepository<Investigation, UUID> {

    List<Investigation> findByIncidentId(UUID incidentId);

    Page<Investigation> findByStatus(InvestigationStatus status, Pageable pageable);
}
