# BCom AI Services API Endpoints

This document provides a comprehensive list of all AI-driven API endpoints available in the BCom AI platform. These endpoints provide advanced anomaly detection, correlation analysis, and operational insights.

---

## 1. Degradation Detection

### `POST /api/v1/anomaly/degradation/network`
*   **Summary**: Detect Network Degradation
*   **Description**: Analyze RF and Traffic metrics at the network level.
*   **Payload**: `network_id` (int), `time_window_hours` (int, default: 24)

### `POST /api/v1/anomaly/degradation/hub`
*   **Summary**: Detect Hub Degradation
*   **Description**: Identify performance issues related specifically to hub antenna systems and alignment.
*   **Payload**: `hub_id` (int), `time_window_hours` (int, default: 24)

### `POST /api/v1/anomaly/degradation/satellite`
*   **Summary**: Detect Satellite Degradation
*   **Description**: Analyze performance metrics for links on a specific satellite to identify transponder or coverage issues.
*   **Payload**: `satellite_id` (int), `time_window_hours` (int, default: 24)

---

## 2. Equipment Health

### `POST /api/v1/anomaly/equipment/health`
*   **Summary**: Analyze Equipment Health
*   **Description**: Verify hardware-specific metrics to identify failing modems, BUCs, or LNBs.
*   **Payload**: `network_id` (int, optional), `link_id` (int, optional), `time_window_hours` (int, default: 24)

---

## 3. Antenna Analysis

### `POST /api/v1/anomaly/antenna/misalignment`
*   **Summary**: Detect Antenna Misalignment
*   **Description**: Correlate inbound and outbound degradation to identify potential antenna pointing issues for a specific link.
*   **Payload**: `link_id` (int), `time_window_hours` (int, default: 24)

### `POST /api/v1/anomaly/antenna/batch-scan`
*   **Summary**: Batch Scan Antenna Misalignment
*   **Description**: Scan all links within a network to identify those with horizontal/vertical pointing anomalies.
*   **Query Params**: `network_id`, `time_window_hours`, `min_confidence`

---

## 4. Satellite Analysis

### `POST /api/v1/anomaly/satellite/interference`
*   **Summary**: Detect Satellite Interference
*   **Description**: Identify external noise or overlapping signal interference affecting satellite reception.
*   **Payload**: `satellite_id` (int), `analysis_type` (str), `time_window_hours` (int, default: 24)

### `POST /api/v1/anomaly/satellite/underperformance`
*   **Summary**: Detect Satellite Underperformance
*   **Description**: Analyze if a satellite is meeting its expected throughput and availability service levels.
*   **Payload**: `satellite_id` (int), `analysis_type` (str), `time_window_hours` (int, default: 24)

---

## 5. Correlation Analysis

### `POST /api/v1/anomaly/correlation/network`
*   **Summary**: Correlate Network Degradation
*   **Description**: Identify network-wide issues by correlating degradation across multiple hubs or satellites.
*   **Payload**: `network_id` (int), `time_window_hours` (int, default: 24)

### `POST /api/v1/anomaly/correlation/hub`
*   **Summary**: Correlate Hub Degradation
*   **Description**: Analyze sites sharing a hub antenna to distinguish between individual equipment failure and common-mode antenna/alignment issues.
*   **Payload**: `hub_id` (int), `time_window_hours` (int, default: 24)

### `POST /api/v1/anomaly/correlation/satellite`
*   **Summary**: Correlate Satellite Degradation
*   **Description**: Analyze sites sharing a satellite transponder to identify wide-area interference or payload performance issues.
*   **Payload**: `satellite_id` (int), `time_window_hours` (int, default: 24)

### `POST /api/v1/anomaly/correlation/link/misalignment`
*   **Summary**: Advanced Link Misalignment Check
*   **Description**: Performs cross-metric correlation (RF vs Traffic) to confirm antenna pointing errors for a single link.
*   **Payload**: `link_id` (int), `time_window_hours` (int, default: 24)

---

## 6. Operational Analytics

### `POST /api/v1/anomaly/analytics/interference/{link_id}`
*   **Summary**: Detailed Interference Analysis
*   **Description**: Analyze correlation between RSL increases and RF metric (EsNo, SNR, etc.) drops to identify external interference.
*   **Query Params**: `link_id` (path), `time_window_hours` (query, default: 24)

### `GET /api/v1/anomaly/analytics/traffic-trends/{network_id}`
*   **Summary**: Analyze Traffic Trends
*   **Description**: Identify significant shifts in traffic volume not directly correlated with VSAT KPI changes.
*   **Response Fields**: `is_trend_shift`, `percent_change`, `direction`, `current_avg_traffic`

### `GET /api/v1/anomaly/analytics/capacity-prediction/{network_id}`
*   **Summary**: Predict Capacity Needs
*   **Description**: Predict future congestion and capacity requirements based on traffic trends and current congestion indices.

### `GET /api/v1/anomaly/analytics/equipment-temperature/{network_id}`
*   **Summary**: Hardware Temperature Monitoring
*   **Description**: Detect sudden spikes in equipment temperature that may indicate hardware stress or impending failure.

---

## 7. Recommendations

### `POST /api/v1/anomaly/recommendations/link/{link_id}`
*   **Summary**: Get Link Recommendation
*   **Description**: Identify optimization opportunities for a specific link using the gradient boosting recommendation model.
*   **Response Data**: `link_id`, `current_grade` (high-precision float), `priority`, `reasons`, `recommended_actions`

### `POST /api/v1/anomaly/recommendations/network/{network_id}`
*   **Summary**: Get Network Recommendations
*   **Description**: Generate a prioritized list of performance optimizations for all links within a specific network.
*   **Query Params**: `min_priority` (low, medium, high, critical)

### `GET /api/v1/anomaly/recommendations/customer/{customer_id}/improvement-plan`
*   **Summary**: Get Customer Improvement Plan
*   **Description**: Generate a high-level strategic plan for network improvements across all service areas for a customer.
*   **Query Params**: `network_id` (optional)

---

## 8. Diagnostics

### `POST /api/v1/anomaly/diagnose`
*   **Summary**: Full Network/Link Diagnosis
*   **Description**: Execute a comprehensive diagnostic suite combining all anomaly detection and correlation modules.
*   **Payload**: `network_id` (int, optional), `link_id` (int, optional), `time_window_hours` (int, default: 24)

### `GET /api/v1/anomaly/summary/{network_id}`
*   **Summary**: Get Network Health Summary
*   **Description**: Retrieve a succinct overview of network health, including the percentage of affected links.
*   **Query Params**: `time_window_hours` (default: 24)

---

## 9. System Monitoring

### `GET /health`
*   **Summary**: General Health Check
*   **Description**: Check the combined health of all system components including database and ML models.

### `GET /health/db`
*   **Summary**: Database Health Check
*   **Description**: Verify the connectivity and responsiveness of the target database.

### `GET /status`
*   **Summary**: Complete System Status
*   **Description**: Get a comprehensive overview of system version, health, metrics, and recent alerts.

### `GET /metrics`
*   **Summary**: System Metrics
*   **Description**: Retrieve real-time performance metrics and event counters.

### `GET /alerts`
*   **Summary**: System Alerts
*   **Description**: Fetch a list of active or resolved system alerts with optional severity filtering.
*   **Query Params**: `severity` (optional), `limit` (default: 100)

### `GET /api/v1/tasks/{task_id}`
*   **Summary**: Get Task Status
*   **Description**: Retrieve the current state, progress, and results of a registered background task.

---

## 10. Entity Lookup

### `GET /api/v1/anomaly/entities/customers`
*   **Summary**: Get All Customers
*   **Description**: Get list of all customers with ID and Name.

### `GET /api/v1/anomaly/entities/networks`
*   **Summary**: Get Networks by Customer
*   **Description**: Get all networks for a specific customer.
*   **Query Params**: `customer_id` (required)

### `GET /api/v1/anomaly/entities/sites`
*   **Summary**: Get Sites by Network
*   **Description**: Get all sites for a specific network.
*   **Query Params**: `customer_id` (required), `network_id` (required)

### `GET /api/v1/anomaly/entities/links`
*   **Summary**: Get Links by Customer
*   **Description**: Get all links for a specific customer.
*   **Query Params**: `customer_id` (required)

---

## 11. Pipelines

### `POST /pipeline/entities/run`
*   **Summary**: Run Entities Pipeline
*   **Description**: Trigger the entities data ingestion and synchronization pipeline as a background task.

### `POST /pipeline/kpis/run`
*   **Summary**: Run KPIs Pipeline
*   **Description**: Trigger the KPI collection and processing pipeline as a background task.

### `POST /pipeline/site_grades/run`
*   **Summary**: Run Site Grades Pipeline
*   **Description**: Trigger the analytical pipeline that calculates site-level performance grades based on historical KPIs.

---

© 2026 BCom Offshore SAL.
