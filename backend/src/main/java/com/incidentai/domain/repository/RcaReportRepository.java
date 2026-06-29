package com.incidentai.domain.repository;

import com.incidentai.domain.entity.RcaReport;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.Optional;
import java.util.UUID;

@Repository
public interface RcaReportRepository extends JpaRepository<RcaReport, UUID> {

    Optional<RcaReport> findByInvestigationId(UUID investigationId);
}
