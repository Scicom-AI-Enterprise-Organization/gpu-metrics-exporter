# GPU Metrics Exporter

Ansible playbook for deploying NVIDIA GPU metrics collection across bare-metal/VM nodes with remote write to Grafana Alloy.

## Architecture

```
GPU Node                           Central Collector
┌────────────────────────────┐     ┌──────────────────┐
│ GPU Exporter :9400         │     │                  │
│  (dcgm or nvidia-smi)      │     │   Alloy/Mimir    │
│ Node Exporter :9100        │     │   Loki           │
│  (CPU, RAM, disk, network) │     │   Grafana        │
│         ↓                  │     │                  │
│   Grafana Alloy Agent      │────▶│                  │
│   - Scrapes GPU metrics    │     └──────────────────┘
│   - Scrapes host metrics   │
│   - Captures XID logs      │
│   - Remote writes          │
└────────────────────────────┘
```

## Exporter Selection

The playbook automatically detects the host environment and selects the appropriate GPU exporter:

```
                    ┌─────────────────────┐
                    │ Detect Virt Type    │
                    │ (systemd-detect-virt)│
                    └─────────┬───────────┘
                              │
              ┌───────────────┴───────────────┐
              ▼                               ▼
    ┌─────────────────┐             ┌─────────────────┐
    │ Container Host  │             │ Bare-Metal/VM   │
    │ (docker, lxc,   │             │ (none, kvm,     │
    │  podman, etc.)  │             │  vmware, etc.)  │
    └────────┬────────┘             └────────┬────────┘
             │                               │
             ▼                               ▼
    ┌─────────────────┐             ┌─────────────────┐
    │ nvidia_gpu_     │             │ Docker installed│
    │ exporter        │             │ and running?    │
    │ (can't install  │             └────────┬────────┘
    │  Docker inside) │                      │
    └─────────────────┘          ┌───────────┴───────────┐
                                 ▼                       ▼
                        ┌──────────────┐        ┌──────────────┐
                        │ Yes          │        │ No           │
                        └──────┬───────┘        └──────┬───────┘
                               │                       │
                               │               ┌───────▼───────┐
                               │               │ Auto-Install  │
                               │               │ Docker +      │
                               │               │ NVIDIA CTK    │
                               │               └───────┬───────┘
                               │                       │
                               └───────────┬───────────┘
                                           ▼
                                  ┌─────────────────┐
                                  │ dcgm-exporter   │
                                  │ (container)     │
                                  └─────────────────┘
```

| Mode | Condition | Exporter | Best For |
|------|-----------|----------|----------|
| `container` | Bare-metal/VM (Docker auto-installed if missing) | dcgm-exporter (Docker) | Most environments |
| `nvidia_smi` | Container host (LXC, Docker, Podman) | nvidia_gpu_exporter | Nested container hosts |

### Auto-Installation of Docker

On bare-metal servers and VMs, the playbook will **automatically install Docker CE and NVIDIA Container Toolkit** if not present. This ensures dcgm-exporter can run in container mode for optimal GPU metrics collection.

Supported operating systems for auto-installation:
- **Debian/Ubuntu** - Uses apt with official Docker and NVIDIA repositories
- **RHEL/CentOS** - Uses dnf with official Docker and NVIDIA repositories

To disable auto-installation (playbook will fail if Docker is not present):
```yaml
# In group_vars or host_vars
install_docker_if_missing: false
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

### 4. Deploy with ansible-pull (Alternative)

For self-provisioning nodes or environments without central Ansible control, use `ansible-pull`:

**One-liner install:**
```bash
curl -sSL https://raw.githubusercontent.com/YOUR_ORG/gpu-metrics-exporter/main/scripts/install-ansible-pull.sh | \
  bash -s -- \
    --repo https://github.com/YOUR_ORG/gpu-metrics-exporter.git \
    --datacenter us-west \
    --cluster training \
    --remote-write https://mimir.example.com/api/v1/push \
    --username gpu-writer \
    --password your-secret
```

**Manual ansible-pull:**
```bash
# Install ansible first
apt-get install -y ansible git

# Run ansible-pull
ansible-pull -U https://github.com/YOUR_ORG/gpu-metrics-exporter.git \
  -i localhost, \
  playbooks/gpu_metrics_local.yml \
  -e "datacenter=us-west" \
  -e "cluster_name=training" \
  -e "alloy_remote_write_url=https://mimir.example.com/api/v1/push" \
  -e "alloy_username=gpu-writer" \
  -e "alloy_password=secret"
```

**Using environment variables:**
```bash
export GPU_METRICS_DATACENTER=us-west
export GPU_METRICS_CLUSTER=training
export ALLOY_REMOTE_WRITE_URL=https://mimir.example.com/api/v1/push
export ALLOY_USERNAME=gpu-writer
export ALLOY_PASSWORD=secret

ansible-pull -U https://github.com/YOUR_ORG/gpu-metrics-exporter.git \
  -i localhost, \
  playbooks/gpu_metrics_local.yml
```

**Using with Ansible Vault:**

If your repository contains vault-encrypted files:
```bash
curl -sSL https://raw.githubusercontent.com/YOUR_ORG/gpu-metrics-exporter/main/scripts/install-ansible-pull.sh | \
  bash -s -- \
    --repo https://github.com/YOUR_ORG/gpu-metrics-exporter.git \
    --datacenter us-west \
    --cluster training \
    --remote-write https://mimir.example.com/api/v1/push \
    --vault-password "your-vault-password"
```

The vault password is stored securely at `/etc/gpu-metrics/.vault_pass` with mode 600.

**Auto-updates with systemd timer:**

The install script creates a systemd timer that runs ansible-pull every 6 hours:
```bash
# Check timer status
systemctl status gpu-metrics-pull.timer

# View next scheduled run
systemctl list-timers gpu-metrics-pull.timer

# Manual trigger
systemctl start gpu-metrics-pull.service

# View logs
journalctl -u gpu-metrics-pull.service
```

## Roles

| Role | Description |
|------|-------------|
| `nvidia_driver_check` | Verifies nvidia-smi is available and GPUs are detected |
| `gpu_exporter` | Auto-installs Docker + NVIDIA Container Toolkit if needed, deploys GPU exporter |
| `node_exporter` | Installs Prometheus node_exporter for host metrics (CPU, RAM, disk, network) |
| `alloy_agent` | Installs Grafana Alloy for remote write and log collection |

## Metrics Collected

### DCGM Exporter (container mode)

DCGM provides detailed datacenter-grade metrics:
- `DCGM_FI_DEV_GPU_UTIL` - GPU utilization %
- `DCGM_FI_DEV_FB_USED` - Framebuffer memory used (bytes)
- `DCGM_FI_DEV_FB_FREE` - Framebuffer memory free (bytes)
- `DCGM_FI_DEV_GPU_TEMP` - GPU temperature (°C)
- `DCGM_FI_DEV_POWER_USAGE` - Power consumption (W)
- `DCGM_FI_DEV_SM_CLOCK` - SM clock frequency
- `DCGM_FI_DEV_MEM_CLOCK` - Memory clock frequency
- `DCGM_FI_DEV_PCIE_TX_THROUGHPUT` - PCIe TX throughput
- `DCGM_FI_DEV_PCIE_RX_THROUGHPUT` - PCIe RX throughput

### nvidia_gpu_exporter (nvidia_smi mode)

Uses nvidia-smi for metrics collection:
- `nvidia_smi_gpu_utilization_percentage` - GPU utilization %
- `nvidia_smi_memory_used_bytes` - GPU memory usage
- `nvidia_smi_memory_total_bytes` - Total GPU memory
- `nvidia_smi_temperature_celsius` - GPU temperature
- `nvidia_smi_power_draw_watts` - Power consumption
- `nvidia_smi_fan_speed_percentage` - Fan speed %
- `nvidia_smi_clocks_current_graphics_hz` - Graphics clock
- `nvidia_smi_clocks_current_memory_hz` - Memory clock

### Node Exporter (host metrics)

Collects host-level metrics via Prometheus node_exporter:
- `node_cpu_seconds_total` - CPU usage by mode (user, system, idle, etc.)
- `node_memory_MemTotal_bytes` - Total memory
- `node_memory_MemAvailable_bytes` - Available memory
- `node_filesystem_size_bytes` - Filesystem total size
- `node_filesystem_avail_bytes` - Filesystem available space
- `node_network_receive_bytes_total` - Network bytes received
- `node_network_transmit_bytes_total` - Network bytes transmitted
- `node_disk_read_bytes_total` - Disk read bytes
- `node_disk_written_bytes_total` - Disk written bytes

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

### DCGM Exporter Queries

```promql
# GPU utilization by node
DCGM_FI_DEV_GPU_UTIL{cluster="training"}

# Memory usage across datacenter
sum by (instance) (DCGM_FI_DEV_FB_USED{datacenter="us-west"})

# Temperature by GPU
DCGM_FI_DEV_GPU_TEMP{gpu=~".*"}
```

### nvidia_gpu_exporter Queries

```promql
# GPU utilization by node
nvidia_smi_gpu_utilization_percentage{cluster="training"}

# Memory usage across datacenter
sum by (instance) (nvidia_smi_memory_used_bytes{datacenter="us-west"})

# Temperature by GPU
nvidia_smi_temperature_celsius{uuid=~"GPU-.*"}
```

## Grafana Dashboard

### Recommended: Combined Dashboard

**Use `dashboards/gpu-metrics-combined.json`** - This is the recommended dashboard that works with both DCGM and nvidia-smi exporters simultaneously. It automatically displays metrics from whichever exporter is running on each node.

```bash
# Import in Grafana
Dashboards > Import > Upload dashboards/gpu-metrics-combined.json
```

### Alternative: Exporter-Specific Dashboards

If you prefer exporter-specific dashboards:

| Dashboard | File | Use When |
|-----------|------|----------|
| DCGM Metrics | `dashboards/gpu-metrics-dcgm.json` | Using only dcgm-exporter |
| nvidia-smi Metrics | `dashboards/gpu-metrics-nvidia-smi.json` | Using only nvidia_gpu_exporter |

### Import Dashboard

1. In Grafana, go to **Dashboards > Import**
2. Upload `dashboards/gpu-metrics-combined.json` (recommended)
3. Select your Prometheus and Loki data sources
4. Click **Import**

### Dashboard Features

| Section | Panels |
|---------|--------|
| **Overview** | Total GPUs, Total Nodes, Avg Utilization, Avg/Max Temperature, Total Power |
| **Host Metrics** | Current CPU/Memory Utilization (bar gauges), CPU/Memory/Network/Disk over time |
| **GPU Utilization** | Time series, Bar gauge per GPU |
| **Memory** | GPU memory usage over time, Usage % bar gauge |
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
2. Import `dashboards/gpu-metrics-combined.json`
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
- Supported OS: Ubuntu/Debian or RHEL/CentOS (for Docker auto-installation)
- Network: Outbound access to Alloy/Loki endpoints and Docker/NVIDIA repositories
- Grafana 10.0+ for dashboard
- Docker & Docker Compose (for local testing only - auto-installed on target nodes)

## Project Structure

```
gpu-metrics-exporter/
├── dashboards/
│   ├── gpu-metrics-combined.json    # Recommended: works with all exporters
│   ├── gpu-metrics-dcgm.json        # DCGM-only dashboard
│   └── gpu-metrics-nvidia-smi.json  # nvidia-smi-only dashboard
├── docker/                          # Local testing stack (LGTM)
├── group_vars/
│   └── gpu_nodes.yml                # Credentials (encrypt with vault)
├── inventory/
│   └── hosts.yml                    # Target hosts inventory
├── playbooks/
│   ├── gpu_metrics.yml              # Main playbook (push mode)
│   └── gpu_metrics_local.yml        # ansible-pull playbook
├── roles/
│   ├── alloy_agent/                 # Grafana Alloy configuration
│   ├── gpu_exporter/                # GPU metrics exporter
│   ├── node_exporter/               # Host metrics exporter
│   └── nvidia_driver_check/         # NVIDIA driver verification
└── scripts/
    └── install-ansible-pull.sh      # One-liner installer for nodes
```

## Contributing

Contributions are welcome! Please feel free to submit issues and pull requests.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
