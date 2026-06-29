package com.incidentai.domain.repository;

import com.incidentai.domain.entity.TimelineEvent;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface TimelineEventRepository extends JpaRepository<TimelineEvent, UUID> {

    List<TimelineEvent> findByInvestigationIdOrderByOccurredAtAsc(UUID investigationId);

    List<TimelineEvent> findByInvestigationIdAndActorTypeOrderByOccurredAtAsc(
            UUID investigationId, TimelineEvent.ActorType actorType);

    long countByInvestigationId(UUID investigationId);
}
