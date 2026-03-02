# BCom AI Services API Endpoints

This document provides a comprehensive list of all AI-driven API endpoints available in the BCom AI platform. These endpoints provide advanced anomaly detection, correlation analysis, and operational insights.

---

## 1. Anomaly Detection

### `POST /api/v1/anomaly/degradation/network`
*   **Summary**: Detect Network Degradation
*   **Description**: Analyze RF and Traffic metrics at the network level.
*   **Payload**: `DegradationRequest`
*   **Key Fields**: `link_id` (int), `degradation_level` (string), `composite_score` (float).

### `POST /api/v1/anomaly/equipment/health`
*   **Summary**: Analyze Equipment Health
*   **Description**: Identify failing modems or signal instability patterns.

---

## 2. Correlation Analysis

### `POST /api/v1/anomaly/correlation/network`
*   **Summary**: Correlate Network Degradation
*   **Logic**: Identifies widespread failures originating from network-level equipment.

### `POST /api/v1/anomaly/correlation/hub`
*   **Summary**: Correlate Hub Degradation
*   **Logic**: Distinguishes between individual link failure and common-mode hub antenna issues.

---

## 3. Operational Analytics

### `POST /api/v1/anomaly/analytics/interference/{link_id}`
*   **Summary**: Detailed Interference Analysis
*   **Description**: Correlates RSL (Received Signal Level) increases with SNR drops.

### `GET /api/v1/anomaly/analytics/traffic-trends/{network_id}`
*   **Summary**: Analyze Traffic Trends
*   **Description**: Identifies usage shifts independent of KPI variations.
*   **Response Fields**: `is_trend_shift`, `percent_change`, `direction`, `current_avg_traffic`

### `GET /api/v1/anomaly/analytics/capacity-prediction/{network_id}`
*   **Summary**: Predict Capacity Needs
*   **Description**: Forecasts congestion trends based on historical traffic growth.

### `GET /api/v1/anomaly/analytics/equipment-temperature/{network_id}`
*   **Summary**: Hardware Temperature Monitoring
*   **Description**: Detect sudden spikes in equipment temperature indicating hardware stress.

---

## 4. Recommendation Engine

### `POST /api/v1/anomaly/recommendations/link/{link_id}`
*   **Summary**: Get Link Recommendation
*   **Response Data**:
    ```json
    {
      "link_id": 123,
      "current_grade": 6.85,
      "priority": "critical",
      "reasons": ["Low availability: 85%", "Signal instability detected"],
      "recommended_actions": ["Realign Antenna", "Check BUC Health"]
    }
    ```
    *Note: `current_grade` is now returned as a high-precision float.*

### `GET /api/v1/anomaly/recommendations/customer/{customer_id}/improvement_plan`
*   **Summary**: Strategic Improvement Plan
*   **Description**: Aggregates link optimizations into a customer-level priority list.

---

## 5. System Monitoring

### `GET /health`
*   **Summary**: Periodic Health Check
*   **Checks**: Database connectivity, Model Manager availability, and SSL status.

### `GET /api/v1/tasks/{task_id}`
*   **Summary**: Track Background Tasks
*   **Description**: Monitor progress of long-running analytics or ETL pipelines.

### `GET /status`
*   **Summary**: Complete System Status
*   **Description**: Get comprehensive overview including version, health, and alerts.

---

## 6. Satellite & Antenna Analysis

### `POST /api/v1/anomaly/satellite/interference`
*   **Summary**: Detect Satellite Interference
*   **Description**: Identify external noise affecting satellite reception.

### `POST /api/v1/anomaly/satellite/underperformance`
*   **Summary**: Detect Satellite Underperformance
*   **Description**: Analyze if satellite is meeting expected throughput levels.

### `POST /api/v1/anomaly/antenna/misalignment`
*   **Summary**: Detect Antenna Misalignment
*   **Description**: Identify potential antenna pointing issues from bidirectional degradation.

---

## New Features (v2.0)

- **Pagination Support**: Use `page` and `page_size` query parameters on list endpoints.
- **Enhanced Health Checks**: ML model availability included in `/health` response.
- **Rate Limiting**: Different limits per endpoint type (analytics: 30/min, recommendations: 50/min).
- **Idempotent Pipelines**: Pipeline runs tracked to prevent duplicate data.

---

© 2026 BCom Offshore SAL.
