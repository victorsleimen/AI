# BCom AI API Documentation

This document provides comprehensive API documentation for the BCom AI platform, covering all AI-driven endpoints for anomaly detection, correlation analysis, operational insights, and recommendations.

---

## Base URL

```
http://localhost:8011
```

---

## Authentication

Currently uses JWT tokens. Include in header:
```
Authorization: Bearer <token>
```

---

## Endpoints Overview

### 1. Degradation Detection

#### 1.1 Detect Network Degradation

Detect RF/Traffic degradation at the network level.

**Endpoint:** `POST /api/v1/anomaly/degradation/network`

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

#### 1.2 Detect Hub Degradation

Identify performance issues related specifically to hub antenna systems and alignment.

**Endpoint:** `POST /api/v1/anomaly/degradation/hub`

**Request:**
```json
{
  "hub_id": 1,
  "time_window_hours": 24
}
```

**Response:**
```json
{
  "status": "success",
  "analysis_type": "hub_degradation",
  "results": [...],
  "summary": {
    "total_links": 50,
    "affected": 10
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 1.3 Detect Satellite Degradation

Analyze performance metrics for links on a specific satellite to identify transponder or coverage issues.

**Endpoint:** `POST /api/v1/anomaly/degradation/satellite`

**Request:**
```json
{
  "satellite_id": 1,
  "time_window_hours": 24
}
```

---

### 2. Equipment Health

#### 2.1 Analyze Equipment Health

Verify hardware-specific metrics to identify failing modems, BUCs, or LNBs.

**Endpoint:** `POST /api/v1/anomaly/equipment/health`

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
  "links_analyzed": 50,
  "issues_found": [
    {
      "link_id": 123,
      "issue_type": "equipment_degradation",
      "details": {...}
    }
  ],
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 3. Antenna Analysis

#### 3.1 Detect Antenna Misalignment

Detect potential antenna pointing issues for a specific link.

**Endpoint:** `POST /api/v1/anomaly/antenna/misalignment`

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
  "recommendations": [
    "Schedule antenna alignment inspection",
    "Verify antenna pointing parameters",
    "Check for physical obstructions or damage"
  ],
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 3.2 Batch Scan Antenna Misalignment

Scan all links within a network to identify those with horizontal/vertical pointing anomalies.

**Endpoint:** `POST /api/v1/anomaly/antenna/batch-scan`

**Query Parameters:**
- `network_id` (required): Network ID to scan
- `time_window_hours` (optional, default: 24): Analysis time window
- `min_confidence` (optional, default: 0.5): Minimum confidence threshold

**Response:**
```json
{
  "status": "success",
  "network_id": 1,
  "total_affected": 5,
  "threshold": 0.5,
  "links": [...],
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 4. Satellite Analysis

#### 4.1 Detect Satellite Interference

Identify external noise or overlapping signal interference affecting satellite reception.

**Endpoint:** `POST /api/v1/anomaly/satellite/interference`

**Request:**
```json
{
  "satellite_id": 1,
  "analysis_type": "interference",
  "time_window_hours": 24
}
```

**Response:**
```json
{
  "satellite_id": 1,
  "analysis_type": "interference",
  "has_issue": true,
  "confidence": 0.75,
  "details": {...},
  "recommendations": [
    "Contact satellite operator for status update",
    "Check for known interference events"
  ],
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 4.2 Detect Satellite Underperformance

Analyze if a satellite is meeting its expected throughput and availability service levels.

**Endpoint:** `POST /api/v1/anomaly/satellite/underperformance`

**Request:**
```json
{
  "satellite_id": 1,
  "analysis_type": "underperformance",
  "time_window_hours": 24
}
```

---

### 5. Correlation Analysis

#### 5.1 Correlate Network Degradation

Identify network-wide issues by correlating degradation across multiple hubs or satellites.

**Endpoint:** `POST /api/v1/anomaly/correlation/network`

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

#### 5.2 Correlate Hub Degradation

Analyze sites sharing a hub antenna to distinguish between individual equipment failure and common-mode antenna/alignment issues.

**Endpoint:** `POST /api/v1/anomaly/correlation/hub`

**Request:**
```json
{
  "hub_id": 1,
  "time_window_hours": 24
}
```

**Response:**
```json
{
  "status": "success",
  "analysis_type": "hub_correlation",
  "hub_id": 1,
  "degradation_summary": {...},
  "alignment_issue_likelihood": 0.75,
  "equipment_issue_likelihood": 0.25,
  "events_count": 15,
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 5.3 Correlate Satellite Degradation

Analyze sites sharing a satellite transponder to identify wide-area interference or payload performance issues.

**Endpoint:** `POST /api/v1/anomaly/correlation/satellite`

**Request:**
```json
{
  "satellite_id": 1,
  "time_window_hours": 24
}
```

#### 5.4 Advanced Link Misalignment Check

Performs cross-metric correlation (RF vs Traffic) to confirm antenna pointing errors for a single link.

**Endpoint:** `POST /api/v1/anomaly/correlation/link/misalignment`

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
  "status": "success",
  "analysis_type": "link_misalignment_correlation",
  "link_id": 123,
  "is_misaligned": true,
  "confidence": 0.8,
  "bidirectional_degradation": true,
  "ib_degradation": 0.185,
  "ob_degradation": 0.152,
  "ib_instability": 0.05,
  "ob_instability": 0.08,
  "evidence": [...],
  "root_cause": {...},
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 6. Operational Analytics

#### 6.1 Traffic Trend Analysis

Identify significant shifts in traffic volume not directly correlated with VSAT KPI changes.

**Endpoint:** `GET /api/v1/anomaly/analytics/traffic-trends/{network_id}`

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

#### 6.2 Capacity Prediction

Predict future congestion and capacity requirements based on traffic trends and current congestion indices.

**Endpoint:** `GET /api/v1/anomaly/analytics/capacity-prediction/{network_id}`

**Response:**
```json
{
  "status": "success",
  "results": {
    "network_id": 1,
    "current_congestion": 0.65,
    "predicted_congestion": 0.78,
    "needs_capacity_upgrade": true,
    "recommendation": "Upgrade capacity",
    "prediction_summary": {
      "predicted_congestion": 0.78,
      "traffic_growth_rate": 0.15,
      "needs_expansion": true,
      "recommendation": "Consider upgrading link capacity within 30 days"
    }
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 6.3 RSL Interference Analysis

Analyze correlation between RSL increases and RF metric drops.

**Endpoint:** `POST /api/v1/anomaly/analytics/interference/{link_id}`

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

#### 6.4 Hardware Temperature Monitoring

Detect sudden spikes in equipment temperature indicating hardware stress.

**Endpoint:** `GET /api/v1/anomaly/analytics/equipment-temperature/{network_id}`

**Response:**
```json
{
  "status": "success",
  "results": {
    "network_id": 1,
    "temperature_spikes": [
      {
        "device_id": "MODEM-123",
        "current_temp": 85.5,
        "z_score": 3.2,
        "threshold": 75.0
      }
    ]
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 7. Recommendations

#### 7.1 Get Link Recommendation

Get optimization recommendations for a specific link.

**Endpoint:** `POST /api/v1/anomaly/recommendations/link/{link_id}`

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
  "timestamp": "2026-03:00:00"
}
```

*-02T10Note: `current_grade` is returned as a high-precision float.*

#### 7.2 Get Network Recommendations

Get prioritized recommendations for all links in a network.

**Endpoint:** `POST /api/v1/anomaly/recommendations/network/{network_id}`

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

#### 7.3 Get Customer Improvement Plan

Generates a high-level strategic plan for network improvements across all service areas for a customer.

**Endpoint:** `GET /api/v1/anomaly/recommendations/customer/{customer_id}/improvement-plan`

**Parameters:**
- `network_id` (query, optional): Optional network ID to filter

---

### 8. Diagnostics

#### 8.1 Full Network/Link Diagnosis

Execute a comprehensive diagnostic suite combining all anomaly detection and correlation modules.

**Endpoint:** `POST /api/v1/anomaly/diagnose`

**Request:**
```json
{
  "network_id": 1,
  "link_id": null,
  "time_window_hours": 24
}
```

**Response:**
```json
{
  "status": "success",
  "diagnosis": {
    "network_level": {...},
    "equipment_health": {...},
    "antenna_alignment": {...},
    "satellite_status": {...}
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 8.2 Network Health Summary

Retrieve a succinct overview of network health, including the percentage of affected links.

**Endpoint:** `GET /api/v1/anomaly/summary/{network_id}`

**Parameters:**
- `time_window_hours` (query, optional, default: 24)

**Response:**
```json
{
  "status": "success",
  "network_id": 1,
  "summary": {
    "total_links": 50,
    "affected_links": 10,
    "health_percentage": 80.0,
    "degradation_breakdown": {...}
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

---

### 9. System Monitoring

#### 9.1 Health Check

Check overall system health. Checks database connectivity, ML model availability, and SSL status.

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

#### 9.2 Database Health Check

Verify the connectivity and responsiveness of the target database.

**Endpoint:** `GET /health/db`

**Response:**
```json
{
  "name": "database",
  "status": "healthy",
  "duration": 0.025,
  "timestamp": 1709376000.0
}
```

#### 9.3 System Status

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
  "version": "1.0.0"
}
```

#### 9.4 System Metrics

Retrieve real-time performance metrics and event counters.

**Endpoint:** `GET /metrics`

**Response:**
```json
{
  "metrics": {
    "http_requests_total": 1500,
    "http_request_duration": {...}
  },
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 9.5 System Alerts

Fetch a list of active or resolved system alerts with optional severity filtering.

**Endpoint:** `GET /alerts`

**Parameters:**
- `severity` (query, optional): Filter by severity (info, warning, error, critical)
- `limit` (query, optional, default: 100): Maximum number of alerts to return

**Response:**
```json
{
  "alerts": [
    {
      "severity": "warning",
      "title": "High Latency Detected",
      "message": "Network-1 showing elevated latency",
      "timestamp": "2026-03-02T09:00:00",
      "labels": {"network_id": "1"},
      "resolved": false
    }
  ],
  "count": 1,
  "timestamp": "2026-03-02T10:00:00"
}
```

#### 9.6 Track Background Tasks

Monitor progress of long-running analytics or ETL pipelines.

**Endpoint:** `GET /api/v1/tasks/{task_id}`

**Response:**
```json
{
  "task_id": "uuid-string",
  "name": "Task Name",
  "status": "running",
  "progress": 50,
  "created_at": "2026-03-02T10:00:00",
  "updated_at": "2026-03-02T10:05:00"
}
```

---

### 10. Entity Lookup Endpoints

#### 10.1 Get All Customers

Retrieve all customers from the database.

**Endpoint:** `GET /api/v1/anomaly/entities/customers`

**Response:**
```json
{
  "status": "success",
  "customers": [
    {
      "customer_id": 1,
      "customer_name": "Customer A"
    }
  ]
}
```

#### 10.2 Get Networks by Customer

Retrieve networks for a specific customer.

**Endpoint:** `GET /api/v1/anomaly/entities/networks`

**Parameters:**
- `customer_id` (query, required): Customer ID

**Response:**
```json
{
  "status": "success",
  "networks": [
    {
      "network_id": 1,
      "network_name": "Network-1"
    }
  ]
}
```

#### 10.3 Get Sites by Network

Retrieve sites for a specific customer and network.

**Endpoint:** `GET /api/v1/anomaly/entities/sites`

**Parameters:**
- `customer_id` (query, required): Customer ID
- `network_id` (query, required): Network ID

**Response:**
```json
{
  "status": "success",
  "sites": [
    {
      "site_id": 1,
      "site_name": "Site-ABC",
      "customer_id": 1,
      "customer_name": "Customer A"
    }
  ]
}
```

#### 10.4 Get Links by Customer

Retrieve links for a specific customer.

**Endpoint:** `GET /api/v1/anomaly/entities/links`

**Parameters:**
- `customer_id` (query, required): Customer ID

**Response:**
```json
{
  "status": "success",
  "links": [
    {
      "link_id": 123,
      "link_name": "Link-123"
    }
  ]
}
```

---

### 11. Pipeline Endpoints

#### 11.1 Run Entities Pipeline

Trigger the entities data ingestion and synchronization pipeline as a background task.

**Endpoint:** `POST /pipeline/entities/run`

**Request:**
```json
{
  "batch_size": 1000,
  "skip_table_creation": false
}
```

**Response:**
```json
{
  "status": "accepted",
  "message": "Entities pipeline started in background",
  "task_id": "uuid-string"
}
```

#### 11.2 Run KPIs Pipeline

Trigger the KPI collection and processing pipeline as a background task.

**Endpoint:** `POST /pipeline/kpis/run`

**Request:**
```json
{
  "batch_size": 500,
  "max_concurrent_requests": 10,
  "skip_table_creation": false
}
```

**Response:**
```json
{
  "status": "accepted",
  "message": "KPIs pipeline started in background",
  "task_id": "uuid-string"
}
```

#### 11.3 Run Site Grades Pipeline

Trigger the analytical pipeline that calculates site-level performance grades based on historical KPIs.

**Endpoint:** `POST /pipeline/site_grades/run`

**Request:**
```json
{
  "batch_size": 1000,
  "skip_table_creation": false
}
```

**Response:**
```json
{
  "status": "accepted",
  "message": "Site grades pipeline started in background",
  "task_id": "uuid-string"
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
GET /api/v1/anomaly/recommendations/network/1?page=1&page_size=20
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
