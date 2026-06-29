package com.incidentai.application.service.impl;

import com.incidentai.api.dto.request.BatchMetricRequest;
import com.incidentai.api.dto.request.CreateMetricRequest;
import com.incidentai.api.dto.response.*;
import com.incidentai.api.exception.ResourceNotFoundException;
import com.incidentai.api.mapper.EntityMapper;
import com.incidentai.application.service.MetricService;
import com.incidentai.domain.entity.Metric;
import com.incidentai.domain.enums.MetricType;
import com.incidentai.domain.repository.MetricRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.*;
import java.util.concurrent.ThreadLocalRandom;
import java.util.stream.Collectors;

@Service
@Transactional
public class MetricServiceImpl implements MetricService {

    private static final Logger log = LoggerFactory.getLogger(MetricServiceImpl.class);
    private static final int BATCH_SIZE = 500;
    private static final int MAX_TIME_SERIES_POINTS = 5_000;

    private final MetricRepository repository;
    private final EntityMapper     mapper;

    public MetricServiceImpl(MetricRepository repository, EntityMapper mapper) {
        this.repository = repository;
        this.mapper     = mapper;
    }

    // ── single ingest ─────────────────────────────────────────────────────────

    @Override
    public MetricResponse ingest(CreateMetricRequest req) {
        return mapper.toMetricResponse(repository.save(toEntity(req)));
    }

    // ── batch ingest ──────────────────────────────────────────────────────────

    @Override
    public BatchIngestResult ingestBatch(BatchMetricRequest req) {
        List<Metric> entities = req.metrics().stream().map(this::toEntity).toList();
        List<List<Metric>> batches = partition(entities, BATCH_SIZE);
        int ingested = 0;
        for (List<Metric> batch : batches) {
            repository.saveAll(batch);
            ingested += batch.size();
        }
        return new BatchIngestResult(entities.size(), ingested);
    }

    // ── paginated query ────────────────────────────────────────────────────────

    @Override
    @Transactional(readOnly = true)
    public PageResponse<MetricResponse> query(int page, int size,
                                              String serviceName, String metricType,
                                              Instant start, Instant end) {
        var pageable = PageRequest.of(page, Math.min(size, 200));
        var result   = repository.search(nb(serviceName), nb(metricType), start, end, pageable);
        return mapper.toPageResponse(result, mapper::toMetricResponse);
    }

    // ── get by id ─────────────────────────────────────────────────────────────

    @Override
    @Transactional(readOnly = true)
    public MetricResponse getById(UUID id) {
        return repository.findById(id)
                .map(mapper::toMetricResponse)
                .orElseThrow(() -> new ResourceNotFoundException("Metric not found: " + id));
    }

    // ── summary (aggregated stats per service+type) ───────────────────────────

    @Override
    @Transactional(readOnly = true)
    public List<MetricSummary> getSummary(String serviceName, Instant start, Instant end) {
        List<Object[]> rows = repository.summarize(nb(serviceName), start, end);

        // Collect all (service, type) pairs so we can batch-fetch latest values
        Map<String, Double> latestValues = new HashMap<>();
        for (Object[] row : rows) {
            String svc  = (String) row[0];
            String type = (String) row[1];
            repository.findFirstByServiceNameAndMetricTypeOrderByTimestampDesc(svc, type)
                    .ifPresent(m -> latestValues.put(svc + ":" + type, m.getValue()));
        }

        return rows.stream().map(row -> {
            String  svc       = (String)  row[0];
            String  type      = (String)  row[1];
            double  min       = ((Number) row[2]).doubleValue();
            double  max       = ((Number) row[3]).doubleValue();
            double  avg       = ((Number) row[4]).doubleValue();
            long    count     = ((Number) row[5]).longValue();
            Instant lastTs    = (Instant) row[6];
            double  current   = latestValues.getOrDefault(svc + ":" + type, avg);
            String  unit      = unitFor(type);
            Double  trend     = (avg == 0.0) ? null : round2((current - avg) / avg * 100.0);
            return new MetricSummary(svc, type, unit, round2(current),
                    round2(min), round2(max), round2(avg), count, lastTs, trend);
        }).collect(Collectors.toList());
    }

    // ── time series ───────────────────────────────────────────────────────────

    @Override
    @Transactional(readOnly = true)
    public MetricTimeSeriesResponse getTimeSeries(String serviceName, String metricType,
                                                  Instant start, Instant end, int limit) {
        int cap = Math.min(limit, MAX_TIME_SERIES_POINTS);
        List<Metric> points = repository.findTimeSeries(
                serviceName, metricType, start, end, PageRequest.of(0, cap));
        List<MetricTimePoint> series = points.stream()
                .map(m -> new MetricTimePoint(m.getTimestamp(), round2(m.getValue())))
                .toList();
        return new MetricTimeSeriesResponse(serviceName, metricType, unitFor(metricType), series);
    }

    // ── distinct service names ────────────────────────────────────────────────

    @Override
    @Transactional(readOnly = true)
    public List<String> getDistinctServiceNames() {
        return repository.findDistinctServiceNames();
    }

    // ── seeder (generates realistic demo data) ────────────────────────────────

    @Override
    public MetricSeedResult seedSampleData(String serviceName, int hoursBack, int intervalMinutes) {
        int safeHours    = Math.min(Math.max(hoursBack, 1), 720);      // 1h – 30 days
        int safeInterval = Math.min(Math.max(intervalMinutes, 1), 60); // 1–60 min
        int totalSlots   = safeHours * 60 / safeInterval;

        Instant now   = Instant.now();
        MetricType[]   types   = MetricType.values();
        List<Metric>   batch   = new ArrayList<>(totalSlots * types.length);

        for (int i = totalSlots; i >= 0; i--) {
            Instant ts       = now.minusSeconds((long) i * safeInterval * 60L);
            double  progress = (double) (totalSlots - i) / totalSlots; // 0.0 → 1.0

            for (MetricType type : types) {
                Metric m = new Metric();
                m.setServiceName(serviceName);
                m.setMetricType(type.name());
                m.setTimestamp(ts);
                m.setUnit(type.getUnit());
                m.setValue(syntheticValue(type, progress, i));
                batch.add(m);

                if (batch.size() >= BATCH_SIZE) {
                    repository.saveAll(batch);
                    batch.clear();
                }
            }
        }
        if (!batch.isEmpty()) repository.saveAll(batch);

        int totalIngested = (totalSlots + 1) * types.length;
        log.info("Seeded {} metric points for service '{}' ({}h, {}min interval)",
                totalIngested, serviceName, safeHours, safeInterval);
        return new MetricSeedResult(serviceName, safeHours, safeInterval, totalSlots + 1, totalIngested);
    }

    // ── helpers ───────────────────────────────────────────────────────────────

    private Metric toEntity(CreateMetricRequest req) {
        Metric m = new Metric();
        m.setServiceName(req.serviceName());
        m.setMetricType(req.metricType());
        m.setValue(req.value());
        m.setTimestamp(req.timestamp());
        m.setUnit(req.unit() != null ? req.unit() : unitFor(req.metricType()));
        return m;
    }

    /** Generates realistic synthetic values with incident spikes. */
    private double syntheticValue(MetricType type, double progress, int slot) {
        ThreadLocalRandom rng = ThreadLocalRandom.current();
        // Two simulated incident windows
        boolean incident = (progress > 0.30 && progress < 0.35)
                        || (progress > 0.70 && progress < 0.75);
        double noise = rng.nextDouble(-1.0, 1.0);

        return round2(switch (type) {
            case CPU_USAGE ->
                    clamp(incident
                            ? 80 + noise * 5
                            : 30 + 20 * Math.sin(progress * Math.PI * 6) + noise * 5,
                            0, 100);
            case MEMORY_USAGE ->
                    clamp(incident
                            ? 75 + noise * 4
                            : 45 + 15 * progress + 5 * Math.sin(progress * Math.PI * 2) + noise * 3,
                            0, 100);
            case RESPONSE_TIME ->
                    clamp(incident
                            ? 800 + noise * 100
                            : 80 + 40 * Math.abs(Math.sin(progress * Math.PI * 4)) + noise * 15,
                            1, Double.MAX_VALUE);
            case ERROR_RATE ->
                    clamp(incident
                            ? 12 + noise * 3
                            : 0.3 + 0.5 * Math.abs(Math.sin(progress * Math.PI * 8)) + Math.abs(noise * 0.2),
                            0, 100);
            case THROUGHPUT ->
                    clamp(incident
                            ? 50 + noise * 20
                            : 200 + 150 * Math.sin(progress * Math.PI * 2) + noise * 20,
                            0, Double.MAX_VALUE);
        });
    }

    private static String unitFor(String metricType) {
        try {
            return MetricType.valueOf(metricType).getUnit();
        } catch (IllegalArgumentException e) {
            return "";
        }
    }

    private static double clamp(double v, double lo, double hi) {
        return Math.max(lo, Math.min(hi, v));
    }

    private static double round2(double v) {
        return Math.round(v * 100.0) / 100.0;
    }

    private static String nb(String s) {
        return (s == null || s.isBlank()) ? null : s;
    }

    private static <T> List<List<T>> partition(List<T> list, int size) {
        List<List<T>> parts = new ArrayList<>();
        for (int i = 0; i < list.size(); i += size) {
            parts.add(list.subList(i, Math.min(list.size(), i + size)));
        }
        return parts;
    }
}
