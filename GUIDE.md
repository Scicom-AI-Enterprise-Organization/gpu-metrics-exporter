# Beginner's Guide: Deploying GPU Metrics on a Real Server

This guide walks you through deploying GPU metrics collection on a real Ubuntu server with NVIDIA GPUs. We'll use a concrete example:

- **Server**: Ubuntu with 2x H100 GPUs
- **IP Address**: 143.1.1.1
- **SSH Key**: Your existing SSH key

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Install Ansible on Your Local Machine](#2-install-ansible-on-your-local-machine)
3. [Clone This Repository](#3-clone-this-repository)
4. [Configure Your Server in the Inventory](#4-configure-your-server-in-the-inventory)
5. [Set Up Your Observability Backend](#5-set-up-your-observability-backend)
6. [Configure Credentials](#6-configure-credentials)
7. [Run the Playbook](#7-run-the-playbook)
8. [Verify Everything Works](#8-verify-everything-works)
9. [Troubleshooting](#9-troubleshooting)

---

## 1. Prerequisites

Before you start, make sure you have:

### On your GPU server (143.1.1.1):
- [ ] Ubuntu 20.04, 22.04, or 24.04
- [ ] NVIDIA drivers installed and working (`nvidia-smi` shows your GPUs)
- [ ] SSH access with your key
- [ ] sudo/root privileges

### On your local machine (where you run Ansible):
- [ ] macOS, Linux, or WSL on Windows
- [ ] Python 3.8+
- [ ] SSH key that can connect to your server

### Verify your GPU server is ready:

```bash
# SSH into your server
ssh -i ~/.ssh/your_key user@143.1.1.1

# Check NVIDIA drivers are working
nvidia-smi
```

You should see output like:
```
+-----------------------------------------------------------------------------+
| NVIDIA-SMI 550.54.15    Driver Version: 550.54.15    CUDA Version: 12.4     |
|-------------------------------+----------------------+----------------------+
| GPU  Name        Persistence-M| Bus-Id        Disp.A | Volatile Uncorr. ECC |
| Fan  Temp  Perf  Pwr:Usage/Cap|         Memory-Usage | GPU-Util  Compute M. |
|===============================+======================+======================|
|   0  NVIDIA H100 80GB    On   | 00000000:1A:00.0 Off |                    0 |
| N/A   32C    P0    72W / 700W |      0MiB / 81559MiB |      0%      Default |
+-------------------------------+----------------------+----------------------+
|   1  NVIDIA H100 80GB    On   | 00000000:1B:00.0 Off |                    0 |
| N/A   31C    P0    70W / 700W |      0MiB / 81559MiB |      0%      Default |
+-------------------------------+----------------------+----------------------+
```

If `nvidia-smi` doesn't work, install NVIDIA drivers first before proceeding.

---

## 2. Install Ansible on Your Local Machine

### macOS:

```bash
# Using Homebrew
brew install ansible
```

### Ubuntu/Debian:

```bash
sudo apt update
sudo apt install ansible
```

### Using pip (any platform):

```bash
pip install ansible
```

### Verify installation:

```bash
ansible --version
# Should show: ansible [core 2.x.x]
```

---

## 3. Clone This Repository

```bash
# Clone the repo
git clone <your-repo-url> gpu-metrics-exporter
cd gpu-metrics-exporter
```

Or if you already have it:
```bash
cd /path/to/gpu-metrics-exporter
```

---

## 4. Configure Your Server in the Inventory

Edit the inventory file to add your server:

```bash
# Open the inventory file
nano inventory/hosts.yml
```

Replace the contents with your server details:

```yaml
---
all:
  children:
    gpu_nodes:
      hosts:
        # Your H100 server
        h100-server:
          ansible_host: 143.1.1.1
          ansible_user: ubuntu                    # or 'root', depending on your setup
          ansible_ssh_private_key_file: ~/.ssh/your_key  # path to your SSH key

          # Labels for Grafana (customize these)
          datacenter: my-datacenter
          cluster_name: production

      vars:
        # Use this if your user needs sudo
        ansible_become: true
        ansible_become_method: sudo
```

### Understanding the configuration:

| Field | Description | Example |
|-------|-------------|---------|
| `h100-server` | A friendly name for your server (any name you want) | `gpu-prod-01` |
| `ansible_host` | The IP address or hostname | `143.1.1.1` |
| `ansible_user` | SSH username | `ubuntu`, `root`, `admin` |
| `ansible_ssh_private_key_file` | Path to your SSH private key | `~/.ssh/id_rsa` |
| `datacenter` | Label for organizing in Grafana | `us-west`, `europe`, etc. |
| `cluster_name` | Another label for Grafana | `training`, `inference`, etc. |

### Test SSH connection:

```bash
# Test that Ansible can connect
ansible -i inventory/hosts.yml gpu_nodes -m ping
```

Expected output:
```
h100-server | SUCCESS => {
    "changed": false,
    "ping": "pong"
}
```

If this fails, check your SSH key and username.

---

## 5. Set Up Your Observability Backend

You need somewhere to send the metrics. You have two options:

### Option A: Use the Local Docker Stack (for testing)

If you just want to test locally first:

```bash
cd docker
docker compose up -d
cd ..
```

Then use these URLs in the next step:
- Metrics: `http://YOUR_LOCAL_IP:9009/api/v1/push`
- Logs: `http://YOUR_LOCAL_IP:3100/loki/api/v1/push`

> **Note**: Replace `YOUR_LOCAL_IP` with your local machine's IP (not `localhost`), so the remote server can reach it.

### Option B: Use Grafana Cloud (recommended for production)

1. Sign up at https://grafana.com/products/cloud/
2. Get your Prometheus remote write URL from: **Grafana Cloud → Prometheus → Details**
3. Get your Loki URL from: **Grafana Cloud → Loki → Details**
4. Create an API key with write permissions

Your URLs will look like:
- Metrics: `https://prometheus-prod-XX-prod-XX.grafana.net/api/prom/push`
- Logs: `https://logs-prod-XX.grafana.net/loki/api/v1/push`

### Option C: Your Own Mimir/Loki/Prometheus Stack

Use whatever remote_write compatible endpoint you have.

---

## 6. Configure Credentials

Edit the credentials file:

```bash
nano group_vars/gpu_nodes.yml
```

Update these values:

```yaml
---
# =============================================================================
# Alloy Remote Write Configuration
# =============================================================================

# Your metrics endpoint (Mimir, Prometheus, Grafana Cloud)
alloy_remote_write_url: "http://YOUR_METRICS_ENDPOINT:9009/api/v1/push"

# Your logs endpoint (Loki, Grafana Cloud)
loki_remote_write_url: "http://YOUR_LOKI_ENDPOINT:3100/loki/api/v1/push"

# Authentication (leave empty if not required)
alloy_username: "your-username"
alloy_password: "your-password-or-api-key"

# =============================================================================
# GPU Exporter Configuration (usually no changes needed)
# =============================================================================

nvidia_gpu_exporter_version: "1.2.1"
nvidia_gpu_exporter_port: 9400
nvidia_gpu_exporter_bind_address: "127.0.0.1"

# =============================================================================
# Alloy Agent Configuration (usually no changes needed)
# =============================================================================

alloy_version: "1.4.2"
gpu_scrape_interval: "15s"
enable_xid_log_collection: true
```

### Encrypt credentials (recommended):

```bash
# Encrypt the file with a password
ansible-vault encrypt group_vars/gpu_nodes.yml

# You'll be prompted to create a password
# Remember this password - you'll need it to run the playbook!
```

To edit the encrypted file later:
```bash
ansible-vault edit group_vars/gpu_nodes.yml
```

---

## 7. Run the Playbook

### Dry run first (see what would happen without making changes):

```bash
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --check
```

Or with vault-encrypted credentials:
```bash
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --check --ask-vault-pass
```

### Run for real:

```bash
# Without vault encryption
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml

# With vault encryption
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --ask-vault-pass
```

### What you'll see:

```
PLAY [Deploy GPU metrics collection stack] *************************************

TASK [Gathering Facts] *********************************************************
ok: [h100-server]

TASK [nvidia_driver_check : Check if nvidia-smi is available] ******************
ok: [h100-server]

TASK [nvidia_driver_check : Display detected GPUs] *****************************
ok: [h100-server] => {
    "msg": "Detected GPUs on h100-server: ['NVIDIA H100 80GB HBM3, GPU-xxxx-xxxx-xxxx', 'NVIDIA H100 80GB HBM3, GPU-yyyy-yyyy-yyyy']"
}

... (more tasks) ...

PLAY RECAP *********************************************************************
h100-server                : ok=25   changed=12   unreachable=0    failed=0
```

If you see `failed=0`, everything worked!

---

## 8. Verify Everything Works

### SSH into your server and check services:

```bash
ssh -i ~/.ssh/your_key ubuntu@143.1.1.1

# Check GPU exporter is running
sudo systemctl status nvidia_gpu_exporter

# Check Alloy is running
sudo systemctl status alloy

# View GPU metrics locally
curl http://127.0.0.1:9400/metrics | head -50

# Check Alloy logs
sudo journalctl -u alloy -f
```

### Check metrics in your backend:

If using the local Docker stack:
1. Open http://localhost:3000 (Grafana)
2. Go to **Explore** → Select **Prometheus**
3. Query: `nvidia_gpu_info{instance="h100-server"}`

You should see your 2 H100 GPUs!

### Check the dashboard:

1. Go to **Dashboards** → **GPU Monitoring** → **NVIDIA GPU Metrics**
2. You should see your server in the **Instance** dropdown
3. Metrics like utilization, temperature, memory should be showing

---

## 9. Troubleshooting

### "Permission denied" when running playbook

```bash
# Make sure you can SSH manually first
ssh -i ~/.ssh/your_key ubuntu@143.1.1.1

# If using a non-root user, ensure ansible_become is set
# In inventory/hosts.yml:
ansible_become: true
```

### "nvidia-smi not found"

The NVIDIA drivers aren't installed on your server. Install them first:
```bash
# On Ubuntu
sudo apt install nvidia-driver-550
sudo reboot
```

### "Connection refused" when checking metrics

The exporter might not have started. Check logs:
```bash
ssh ubuntu@143.1.1.1 "sudo journalctl -u nvidia_gpu_exporter -n 50"
```

### Metrics not appearing in Grafana

1. Check Alloy is running: `sudo systemctl status alloy`
2. Check Alloy logs: `sudo journalctl -u alloy -f`
3. Verify the remote_write URL is correct and reachable
4. Check authentication credentials

### "Host key verification failed"

```bash
# Add the server to known_hosts
ssh-keyscan 143.1.1.1 >> ~/.ssh/known_hosts
```

Or disable host key checking (less secure):
```bash
export ANSIBLE_HOST_KEY_CHECKING=False
ansible-playbook ...
```

---

## Quick Reference

### Common Commands

```bash
# Test connectivity
ansible -i inventory/hosts.yml gpu_nodes -m ping

# Dry run
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --check

# Deploy
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --ask-vault-pass

# Deploy to specific host only
ansible-playbook -i inventory/hosts.yml playbooks/gpu_metrics.yml --limit h100-server

# View encrypted credentials
ansible-vault view group_vars/gpu_nodes.yml

# Edit encrypted credentials
ansible-vault edit group_vars/gpu_nodes.yml
```

### File Locations on GPU Server (after deployment)

| Component | Location |
|-----------|----------|
| GPU Exporter binary | `/usr/local/bin/nvidia_gpu_exporter` |
| GPU Exporter service | `/etc/systemd/system/nvidia_gpu_exporter.service` |
| Alloy binary | `/usr/local/bin/alloy` |
| Alloy config | `/etc/alloy/config.alloy` |
| Alloy service | `/etc/systemd/system/alloy.service` |
| Alloy data | `/var/lib/alloy/` |

### Service Management (on GPU server)

```bash
# Restart services
sudo systemctl restart nvidia_gpu_exporter
sudo systemctl restart alloy

# View logs
sudo journalctl -u nvidia_gpu_exporter -f
sudo journalctl -u alloy -f

# Stop services
sudo systemctl stop nvidia_gpu_exporter alloy
```

---

## Adding More Servers

To add more GPU servers, simply add them to your inventory:

```yaml
# inventory/hosts.yml
all:
  children:
    gpu_nodes:
      hosts:
        h100-server-1:
          ansible_host: 143.1.1.1
          ansible_user: ubuntu
          ansible_ssh_private_key_file: ~/.ssh/your_key
          datacenter: us-west
          cluster_name: training

        h100-server-2:
          ansible_host: 143.1.1.2
          ansible_user: ubuntu
          ansible_ssh_private_key_file: ~/.ssh/your_key
          datacenter: us-west
          cluster_name: training

        a100-inference:
          ansible_host: 10.0.0.50
          ansible_user: root
          datacenter: us-east
          cluster_name: inference
```

Then run the playbook again - it will configure all servers in parallel.

---

## Need Help?

- Check the [README.md](README.md) for more details
- Test locally first using the [Docker stack](docker/)
- Open an issue on GitHub
