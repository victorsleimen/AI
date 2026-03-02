# BCAI API Documentation

This document provides comprehensive API documentation with examples for the BCom AI platform.

---

## Base URL

```
http://localhost:8011/api/v1
```

---

## Authentication

Currently uses JWT tokens. Include in header:
```
Authorization: Bearer <token>
```

---

## Endpoints Overview

### 1. Anomaly Detection

#### 1.1 Detect Network Degradation

Detect RF/Traffic degradation at the network level.

**Endpoint:** `POST /anomaly/degradation/network`

**Request:**
```json
{
  "network_id": 1,
  "time_window_hours": 24
}
```

**Response:**
```json
{
  "status": "success",
  "analysis_type": "network_degradation",
  "results": [
    {
      "entity_id": 123,
      "entity_name": "Link-123",
      "entity_type": "link",
      "ib_degradation": 0.15,
      "ob_degradation": 0.12,
      "instability_score": 0.08,
      "availability": 0.98,
      "performance": 0.95,
      "latency": 250.0,
      "anomaly_score": 0.35,
      "degradation_level": "medium"
    }
  ],
  "summary": {
    "total_links": 50,
    "critical": 2,
    "high": 5,
    "medium": 10,
    "low": 8,
    "normal": 25
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 1.2 Detect Antenna Misalignment

Detect potential antenna pointing issues for a specific link.

**Endpoint:** `POST /anomaly/antenna/misalignment`

**Request:**
```json
{
  "link_id": 123,
  "time_window_hours": 24
}
```

**Response:**
```json
{
  "is_misaligned": true,
  "confidence": 0.75,
  "evidence": [
    "High inbound degradation: 18.5%",
    "High outbound degradation: 15.2%",
    "Both directions show elevated degradation"
  ],
  "ib_degradation": 0.185,
  "ob_degradation": 0.152,
  "ib_instability": 0.05,
  "ob_instability": 0.08,
  "recommendations": [
    "Schedule antenna alignment inspection",
    "Verify antenna pointing parameters",
    "Check for physical obstructions or damage"
  ],
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 2. Correlation Analysis

#### 2.1 Correlate Network Degradation

Identify network-wide issues by correlating degradation across multiple links.

**Endpoint:** `POST /anomaly/correlation/network`

**Request:**
```json
{
  "network_id": 1,
  "time_window_hours": 24
}
```

**Response:**
```json
{
  "status": "success",
  "analysis_type": "network_correlation",
  "network_id": 1,
  "degradation_summary": {
    "network_id": 1,
    "total_records": 500,
    "unique_links": 50,
    "avg_grade": 7.5,
    "critical_count": 2,
    "warning_count": 10,
    "critical_percentage": 4.0,
    "temporal_correlation": {
      "detected": true,
      "event_count": 3,
      "max_simultaneous_critical": 4,
      "worst_avg_grade": 5.8
    }
  },
  "equipment_failure_likelihood": 0.85,
  "events_count": 45,
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 3. Operational Analytics

#### 3.1 Traffic Trend Analysis

Identify significant shifts in traffic volume.

**Endpoint:** `GET /anomaly/analytics/traffic-trends/{network_id}`

**Response:**
```json
{
  "status": "success",
  "results": {
    "network_id": 1,
    "current_avg_traffic": 150.5,
    "percent_change": 35.2,
    "is_trend_shift": true,
    "direction": "increase",
    "confidence": 0.8
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 3.2 Capacity Prediction

Predict future congestion and capacity requirements.

**Endpoint:** `GET /anomaly/analytics/capacity-prediction/{network_id}`

**Response:**
```json
{
  "status": "success",
  "results": {
    "network_id": 1,
    "current_congestion": 0.65,
    "predicted_congestion": 0.78,
    "needs_capacity_upgrade": true,
    "recommendation": "Upgrade capacity"
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 3.3 RSL Interference Analysis

Analyze correlation between RSL increases and RF metric drops.

**Endpoint:** `POST /anomaly/analytics/interference/{link_id}`

**Parameters:**
- `link_id` (path): Link ID to analyze
- `time_window_hours` (query, optional): Analysis window (default: 24)

**Response:**
```json
{
  "status": "success",
  "results": {
    "has_interference": true,
    "confidence": 0.7,
    "evidence": [
      "SNR dropped (-2.5) while RSL increased (1.2)"
    ],
    "rsl_trend": 1.2
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 4. Recommendations

#### 4.1 Get Link Recommendation

Get optimization recommendations for a specific link.

**Endpoint:** `POST /anomaly/recommendations/link/{link_id}`

**Response:**
```json
{
  "status": "success",
  "link_id": 123,
  "recommendation": {
    "link_id": 123,
    "link_name": "Site-ABC",
    "network_name": "Network-1",
    "current_grade": 6.85,
    "priority": "high",
    "reasons": ["Below threshold grade: 6.85"],
    "recommended_actions": ["Realign antenna", "Check BUC health"]
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 4.2 Get Network Recommendations

Get prioritized recommendations for all links in a network.

**Endpoint:** `POST /anomaly/recommendations/network/{network_id}`

**Parameters:**
- `min_priority` (query): Minimum priority (low, medium, high, critical)

**Response:**
```json
{
  "status": "success",
  "network_id": 1,
  "total_recommendations": 15,
  "recommendations": [
    {
      "link_id": 123,
      "link_name": "Site-ABC",
      "network_name": "Network-1",
      "current_grade": 6.85,
      "priority": "high",
      "confidence": 0.85,
      "reasons": ["Below threshold grade: 6.85"],
      "recommended_actions": ["Realign antenna"]
    }
  ],
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 5. System Monitoring

#### 5.1 Health Check

Check overall system health.

**Endpoint:** `GET /health`

**Response:**
```json
{
  "status": "healthy",
  "checks": {
    "database": {
      "name": "database",
      "status": "healthy",
      "duration": 0.025,
      "timestamp": 1709376000.0
    },
    "ml_models": {
      "name": "ml_models",
      "status": "healthy",
      "models_available": [
        "isolation_forest_network",
        "gb_recommendation"
      ],
      "timestamp": 1709376000.0
    }
  },
  "timestamp": 1709376000.0
}
```

#### 5.2 System Status

Get comprehensive system status.

**Endpoint:** `GET /status`

**Response:**
```json
{
  "timestamp": 1709376000.0,
  "health": {
    "status": "healthy",
    "checks": {...}
  },
  "metrics": {
    "http_requests_total": [...],
    "http_request_duration": [...]
  },
  "recent_alerts": [],
  "version": "2.0.0"
}
```

---

## Error Responses

All errors follow this format:

```json
{
  "error": {
    "code": "VAL_6000",
    "message": "Request validation failed",
    "details": {
      "errors": [...]
    }
  }
}
```

### Common Error Codes

| Code | Description |
|------|-------------|
| DB_1000 | Database connection error |
| API_2000 | API connection error |
| PIPE_3000 | Pipeline execution error |
| VAL_6000 | Validation error |
| GEN_9000 | Internal server error |

---

## Pagination

For endpoints returning lists, use query parameters:

```
GET /anomaly/recommendations/network/1?page=1&page_size=20
```

**Response includes:**
```json
{
  "items": [...],
  "total": 50,
  "page": 1,
  "page_size": 20,
  "total_pages": 3,
  "has_next": true,
  "has_previous": false
}
```

---

## Rate Limits

| Endpoint Type | Limit |
|--------------|-------|
| Health checks | 200/min |
| Default | 60/min |
| Analytics | 30/min |
| Recommendations | 50/min |
| Pipeline triggers | 10/min |

---

© 2026 BCom Offshore SAL.
