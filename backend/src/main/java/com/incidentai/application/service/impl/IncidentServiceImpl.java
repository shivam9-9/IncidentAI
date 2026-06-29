package com.incidentai.application.service.impl;

import com.incidentai.api.dto.request.CreateIncidentRequest;
import com.incidentai.api.dto.request.UpdateIncidentRequest;
import com.incidentai.api.dto.response.IncidentResponse;
import com.incidentai.api.dto.response.IncidentStatsResponse;
import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.api.exception.ResourceNotFoundException;
import com.incidentai.api.mapper.EntityMapper;
import com.incidentai.application.service.IncidentService;
import com.incidentai.domain.entity.Incident;
import com.incidentai.domain.enums.IncidentSeverity;
import com.incidentai.domain.enums.IncidentStatus;
import com.incidentai.domain.repository.IncidentRepository;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Pageable;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.UUID;

@Service
@Transactional
public class IncidentServiceImpl implements IncidentService {

    private final IncidentRepository incidentRepository;
    private final EntityMapper mapper;

    public IncidentServiceImpl(IncidentRepository incidentRepository, EntityMapper mapper) {
        this.incidentRepository = incidentRepository;
        this.mapper = mapper;
    }

    @Override
    public IncidentResponse create(CreateIncidentRequest request) {
        Incident incident = new Incident();
        incident.setTitle(request.title().strip());
        incident.setDescription(request.description());
        incident.setSeverity(request.severity());
        incident.setStatus(request.status() != null ? request.status() : IncidentStatus.OPEN);
        return mapper.toIncidentResponse(incidentRepository.save(incident));
    }

    @Override
    @Transactional(readOnly = true)
    public IncidentResponse getById(UUID id) {
        return incidentRepository.findById(id)
                .map(mapper::toIncidentResponse)
                .orElseThrow(() -> new ResourceNotFoundException("Incident not found: " + id));
    }

    @Override
    @Transactional(readOnly = true)
    public PageResponse<IncidentResponse> list(int page, int size, IncidentStatus status, IncidentSeverity severity) {
        Pageable pageable = PageRequest.of(page, Math.min(size, 100), Sort.by("createdAt").descending());
        Page<Incident> result;
        if (status != null && severity != null) {
            result = incidentRepository.findByStatusAndSeverity(status, severity, pageable);
        } else if (status != null) {
            result = incidentRepository.findByStatus(status, pageable);
        } else if (severity != null) {
            result = incidentRepository.findBySeverity(severity, pageable);
        } else {
            result = incidentRepository.findAll(pageable);
        }
        return mapper.toPageResponse(result, mapper::toIncidentResponse);
    }

    @Override
    public IncidentResponse update(UUID id, UpdateIncidentRequest request) {
        Incident incident = incidentRepository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Incident not found: " + id));
        if (request.title() != null && !request.title().isBlank()) {
            incident.setTitle(request.title().strip());
        }
        if (request.description() != null) {
            incident.setDescription(request.description());
        }
        if (request.severity() != null) {
            incident.setSeverity(request.severity());
        }
        if (request.status() != null) {
            incident.setStatus(request.status());
        }
        return mapper.toIncidentResponse(incidentRepository.save(incident));
    }

    @Override
    public void delete(UUID id) {
        if (!incidentRepository.existsById(id)) {
            throw new ResourceNotFoundException("Incident not found: " + id);
        }
        incidentRepository.deleteById(id);
    }

    @Override
    @Transactional(readOnly = true)
    public IncidentStatsResponse getStats() {
        long total = incidentRepository.count();
        long open = incidentRepository.countByStatus(IncidentStatus.OPEN);
        long investigating = incidentRepository.countByStatus(IncidentStatus.INVESTIGATING);
        long critical = incidentRepository.countActiveCritical();
        long resolved = incidentRepository.countByStatus(IncidentStatus.RESOLVED);
        return new IncidentStatsResponse(total, open, investigating, critical, resolved);
    }
}
