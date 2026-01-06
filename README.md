# GPU Metrics Exporter

Ansible playbook for deploying NVIDIA GPU metrics collection across bare-metal/VM nodes with remote write to Grafana Alloy.

## Architecture

```
GPU Node                           Central Collector
┌────────────────────────────┐     ┌──────────────────┐
│ nvidia_gpu_exporter :9400  │     │                  │
│         ↓                  │     │   Alloy/Mimir    │
│   Grafana Alloy Agent      │────▶│   Loki           │
│   - Scrapes metrics        │     │   Grafana        │
│   - Captures XID logs      │     │                  │
│   - Remote writes          │     └──────────────────┘
└────────────────────────────┘
```

## Quick Start

### 1. Configure Inventory

Edit `inventory/hosts.yml` with your GPU nodes:

```yaml
training_cluster:
  vars:
    datacenter: us-west
    cluster_name: training
  hosts:
    gpu-node-001:
      ansible_host: 10.0.1.1
```

### 2. Configure Credentials

Edit `group_vars/gpu_nodes.yml`:

```yaml
alloy_remote_write_url: "https://your-alloy.example.com/api/v1/push"
loki_remote_write_url: "https://your-loki.example.com/loki/api/v1/push"
alloy_username: "gpu-metrics-writer"
alloy_password: "your-password"
```

Encrypt with Ansible Vault:
```bash
ansible-vault encrypt group_vars/gpu_nodes.yml
```

### 3. Deploy

```bash
# Full deployment
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --ask-vault-pass

# Dry run
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --check

# Limit to specific cluster
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --limit training_cluster
```

## Roles

| Role | Description |
|------|-------------|
| `nvidia_driver_check` | Verifies nvidia-smi is available and GPUs are detected |
| `nvidia_gpu_exporter` | Installs nvidia_gpu_exporter for Prometheus metrics |
| `alloy_agent` | Installs Grafana Alloy for remote write and log collection |

## Metrics Collected

GPU metrics from `nvidia_gpu_exporter`:
- `nvidia_gpu_utilization` - GPU utilization %
- `nvidia_gpu_memory_used_bytes` - GPU memory usage
- `nvidia_gpu_temperature_celsius` - GPU temperature
- `nvidia_gpu_power_usage_watts` - Power consumption
- `nvidia_gpu_fan_speed_percent` - Fan speed (consumer GPUs)
- And more...

## Labels

Each metric includes:
- `uuid` - Unique GPU identifier
- `gpu_name` - GPU model name
- `instance` - Hostname
- `datacenter` - Datacenter location
- `cluster` - Cluster name

## XID Error Logs

When `enable_xid_log_collection: true`, kernel logs containing NVIDIA XID errors are forwarded to Loki.

Common XID codes:
- 48, 63, 64, 92, 94, 95: Memory errors
- 79: "GPU fell off the bus"
- 31, 32: Clocking errors

Query in Grafana:
```logql
{job="gpu_xid_errors"} |= "Xid"
```

## Grafana Queries

```promql
# GPU utilization by node
nvidia_gpu_utilization{cluster="training"}

# Memory usage across datacenter
sum by (instance) (nvidia_gpu_memory_used_bytes{datacenter="us-west"})

# Temperature by GPU
nvidia_gpu_temperature_celsius{uuid=~"GPU-.*"}
```

## Grafana Dashboard

Import the dashboard from `dashboards/gpu-metrics.json`:

1. In Grafana, go to **Dashboards > Import**
2. Upload `dashboards/gpu-metrics.json` or paste its contents
3. Select your Prometheus and Loki data sources
4. Click **Import**

### Dashboard Features

| Section | Panels |
|---------|--------|
| **Overview** | Total GPUs, Total Nodes, Avg Utilization, Avg/Max Temperature, Total Power |
| **Utilization** | Time series, Bar gauge per GPU |
| **Memory** | Usage over time, Usage % bar gauge |
| **Temperature** | Time series with thresholds, Current temp bar gauge |
| **Power** | Per-GPU power, Stacked power by node |
| **Fan Speed** | Fan speed % (consumer GPUs only) |
| **Clocks** | Graphics clock, Memory clock |
| **Inventory** | Table with all GPUs, UUIDs, driver versions |
| **XID Errors** | Log panel showing GPU error logs from Loki |

### Filters

The dashboard includes dropdown filters for:
- **Datacenter** - Filter by datacenter location
- **Cluster** - Filter by cluster name
- **Instance** - Filter by specific node hostname

## Local Testing (Docker Compose)

Test the entire stack locally without real GPUs using the included LGTM stack (Loki, Grafana, Tempo, Mimir).

### Quick Start

```bash
cd docker
docker compose up -d
```

Open http://localhost:3000 (login: `admin` / `admin`)

### What's Included

| Service | Port | Description |
|---------|------|-------------|
| **Grafana** | 3000 | Dashboards and visualization |
| **Mimir** | 9009 | Prometheus-compatible metrics storage |
| **Loki** | 3100 | Log aggregation |
| **Alloy** | 12345 | Central collector (UI) |
| **GPU Simulator** | - | Generates fake GPU metrics |

### Simulated Environment

The GPU simulator creates:
- **3 nodes**: `gpu-node-001`, `gpu-node-002`, `gpu-node-003`
- **12 GPUs**: 4 GPUs per node (mix of A100, H100, RTX 4090)
- **2 datacenters**: `us-west` (training), `us-east` (inference)
- **Realistic patterns**: Utilization cycles, temperature fluctuations
- **XID errors**: Randomly generated every ~60 seconds

### Accessing the Dashboard

1. Go to http://localhost:3000
2. Navigate to **Dashboards → GPU Monitoring → NVIDIA GPU Metrics**
3. Use the dropdown filters to explore by datacenter, cluster, or instance

### Viewing Logs

```bash
# Check GPU simulator logs
docker logs -f gpu-simulator

# Check Alloy collector logs
docker logs -f alloy
```

### Stopping

```bash
cd docker
docker compose down

# Remove all data
docker compose down -v
```

## Requirements

- Ansible 2.9+
- Target nodes: Linux with NVIDIA drivers installed
- Network: Outbound access to Alloy/Loki endpoints
- Grafana 10.0+ for dashboard
- Docker & Docker Compose (for local testing)
