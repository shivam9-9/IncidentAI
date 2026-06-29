package com.incidentai.domain.repository;

import com.incidentai.domain.entity.AgentFinding;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.UUID;

@Repository
public interface AgentFindingRepository extends JpaRepository<AgentFinding, UUID> {

    List<AgentFinding> findByInvestigationId(UUID investigationId);
}
