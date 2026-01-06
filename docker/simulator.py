#!/usr/bin/env python3
"""
GPU Metrics Simulator

Generates fake NVIDIA GPU metrics and XID error logs for testing the
observability stack without real GPUs.

Simulates:
- 3 nodes with 4 GPUs each (12 GPUs total)
- Realistic utilization patterns with workload cycles
- Memory usage
- Temperature fluctuations
- Power consumption
- Occasional XID errors

Exposes metrics at http://0.0.0.0:8000/metrics for Prometheus/Alloy to scrape.
"""

import time
import random
import math
import threading
import requests
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime

# Configuration
METRICS_PORT = 8000
LOKI_URL = "http://alloy:3101/loki/api/v1/push"
XID_ERROR_INTERVAL = 60  # seconds between potential XID errors

# Simulated cluster
NODES = [
    {"hostname": "gpu-node-001", "datacenter": "us-west", "cluster": "training"},
    {"hostname": "gpu-node-002", "datacenter": "us-west", "cluster": "training"},
    {"hostname": "gpu-node-003", "datacenter": "us-east", "cluster": "inference"},
]

GPU_MODELS = [
    ("NVIDIA A100-SXM4-80GB", 80 * 1024**3),
    ("NVIDIA A100-SXM4-40GB", 40 * 1024**3),
    ("NVIDIA H100-SXM5-80GB", 80 * 1024**3),
    ("NVIDIA RTX 4090", 24 * 1024**3),
]


def generate_uuid(node_idx, gpu_idx):
    """Generate consistent GPU UUID"""
    random.seed(node_idx * 100 + gpu_idx)
    uuid = f"GPU-{node_idx:04x}{gpu_idx:04x}-{random.randint(1000,9999):04x}-{random.randint(1000,9999):04x}-{random.randint(1000,9999):04x}-{random.randint(100000000000,999999999999):012x}"
    random.seed()  # Reset seed
    return uuid


class GPU:
    """Represents a simulated GPU with state"""

    def __init__(self, node, index, node_idx):
        random.seed(node_idx * 100 + index)
        model, memory = random.choice(GPU_MODELS)
        self.node = node
        self.index = index
        self.uuid = generate_uuid(node_idx, index)
        self.model = model
        self.memory_total = memory
        self.driver_version = "550.54.15"

        # Simulation state
        self.base_utilization = random.uniform(20, 80)
        self.base_temp = random.uniform(35, 50)
        self.workload_phase = random.uniform(0, 2 * math.pi)
        random.seed()

    def get_metrics(self, elapsed_time):
        """Generate current metrics"""
        # Simulate workload patterns (sinusoidal with noise)
        phase = self.workload_phase + elapsed_time * 0.02
        workload_factor = 0.5 + 0.5 * math.sin(phase)

        utilization = min(100, max(0,
            self.base_utilization * workload_factor + random.gauss(0, 5)
        ))

        memory_used = int(self.memory_total * (0.2 + 0.6 * workload_factor + random.gauss(0, 0.03)))
        memory_used = max(0, min(self.memory_total, memory_used))

        temp = self.base_temp + utilization * 0.45 + random.gauss(0, 1.5)
        temp = max(30, min(92, temp))

        power = 80 + utilization * 3.2 + random.gauss(0, 8)
        power = max(80, min(450, power))

        fan_speed = max(0, min(100, 25 + temp * 0.8 + random.gauss(0, 2)))

        graphics_clock = int(1400 + utilization * 6 + random.gauss(0, 30))
        memory_clock = int(1600 + utilization * 2 + random.gauss(0, 20))

        return {
            "utilization": utilization,
            "memory_used": memory_used,
            "temperature": temp,
            "power": power,
            "fan_speed": fan_speed,
            "graphics_clock": graphics_clock,
            "memory_clock": memory_clock,
        }

    def get_labels(self):
        """Get Prometheus labels"""
        return {
            "instance": self.node["hostname"],
            "datacenter": self.node["datacenter"],
            "cluster": self.node["cluster"],
            "index": str(self.index),
            "uuid": self.uuid,
            "gpu_name": self.model,
            "driver_version": self.driver_version,
        }


class GPUSimulator:
    """Manages all simulated GPUs"""

    def __init__(self):
        self.gpus = []
        self.start_time = time.time()

        for node_idx, node in enumerate(NODES):
            for gpu_idx in range(4):
                self.gpus.append(GPU(node, gpu_idx, node_idx))

        print(f"Initialized {len(self.gpus)} GPUs across {len(NODES)} nodes")

    def get_prometheus_metrics(self):
        """Generate Prometheus-format metrics"""
        elapsed = time.time() - self.start_time
        lines = []

        # Add HELP and TYPE for each metric
        metrics_meta = [
            ("nvidia_gpu_info", "gauge", "GPU information"),
            ("nvidia_gpu_duty_cycle", "gauge", "GPU utilization percentage"),
            ("nvidia_gpu_memory_total_bytes", "gauge", "Total GPU memory in bytes"),
            ("nvidia_gpu_memory_used_bytes", "gauge", "Used GPU memory in bytes"),
            ("nvidia_gpu_temperature_celsius", "gauge", "GPU temperature in Celsius"),
            ("nvidia_gpu_power_usage_milliwatts", "gauge", "GPU power usage in milliwatts"),
            ("nvidia_gpu_fanspeed_percent", "gauge", "GPU fan speed percentage"),
            ("nvidia_gpu_clock_graphics_hz", "gauge", "GPU graphics clock in Hz"),
            ("nvidia_gpu_clock_memory_hz", "gauge", "GPU memory clock in Hz"),
        ]

        for name, mtype, help_text in metrics_meta:
            lines.append(f"# HELP {name} {help_text}")
            lines.append(f"# TYPE {name} {mtype}")

        # Add metrics for each GPU
        for gpu in self.gpus:
            labels = gpu.get_labels()
            metrics = gpu.get_metrics(elapsed)
            label_str = ",".join(f'{k}="{v}"' for k, v in labels.items())

            lines.append(f"nvidia_gpu_info{{{label_str}}} 1")
            lines.append(f"nvidia_gpu_duty_cycle{{{label_str}}} {metrics['utilization']:.2f}")
            lines.append(f"nvidia_gpu_memory_total_bytes{{{label_str}}} {gpu.memory_total}")
            lines.append(f"nvidia_gpu_memory_used_bytes{{{label_str}}} {metrics['memory_used']}")
            lines.append(f"nvidia_gpu_temperature_celsius{{{label_str}}} {metrics['temperature']:.1f}")
            lines.append(f"nvidia_gpu_power_usage_milliwatts{{{label_str}}} {int(metrics['power'] * 1000)}")
            lines.append(f"nvidia_gpu_fanspeed_percent{{{label_str}}} {metrics['fan_speed']:.1f}")
            lines.append(f"nvidia_gpu_clock_graphics_hz{{{label_str}}} {metrics['graphics_clock'] * 1000000}")
            lines.append(f"nvidia_gpu_clock_memory_hz{{{label_str}}} {metrics['memory_clock'] * 1000000}")

        return "\n".join(lines) + "\n"


# Global simulator instance
simulator = GPUSimulator()


class MetricsHandler(BaseHTTPRequestHandler):
    """HTTP handler for /metrics endpoint"""

    def do_GET(self):
        if self.path == "/metrics":
            metrics = simulator.get_prometheus_metrics()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(metrics)))
            self.end_headers()
            self.wfile.write(metrics.encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        # Suppress request logging
        pass


def generate_xid_errors():
    """Background thread to occasionally generate XID errors"""
    xid_codes = [
        (48, "Double Bit ECC Error"),
        (63, "ECC page retirement recording event"),
        (64, "ECC page retirement recording failure"),
        (79, "GPU has fallen off the bus"),
        (92, "High single-bit ECC error rate"),
        (94, "Contained ECC error"),
    ]

    time.sleep(30)  # Initial delay

    while True:
        try:
            if random.random() < 0.3:  # 30% chance each interval
                gpu = random.choice(simulator.gpus)
                xid_code, xid_desc = random.choice(xid_codes)

                log_entry = {
                    "streams": [
                        {
                            "stream": {
                                "job": "gpu_xid_errors",
                                "instance": gpu.node["hostname"],
                                "datacenter": gpu.node["datacenter"],
                                "cluster": gpu.node["cluster"],
                                "xid_code": str(xid_code),
                            },
                            "values": [
                                [
                                    str(int(time.time() * 1e9)),
                                    f"NVRM: Xid (PCI:0000:{random.randint(0,99):02x}:00): {xid_code}, pid={random.randint(1000,9999)}, name=python, {xid_desc}"
                                ]
                            ]
                        }
                    ]
                }

                response = requests.post(
                    LOKI_URL,
                    json=log_entry,
                    headers={"Content-Type": "application/json"},
                    timeout=5
                )
                if response.status_code in (200, 204):
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Generated XID {xid_code} error for {gpu.node['hostname']} GPU {gpu.index}")
                else:
                    print(f"Log push failed: {response.status_code}")

        except Exception as e:
            print(f"XID error generation failed: {e}")

        time.sleep(XID_ERROR_INTERVAL)


def main():
    print("=" * 60)
    print("GPU Metrics Simulator")
    print("=" * 60)
    print(f"Metrics endpoint: http://0.0.0.0:{METRICS_PORT}/metrics")
    print(f"Simulating: {len(simulator.gpus)} GPUs across {len(NODES)} nodes")
    print("=" * 60)

    # Start XID error generator in background
    xid_thread = threading.Thread(target=generate_xid_errors, daemon=True)
    xid_thread.start()

    # Start HTTP server
    server = HTTPServer(("0.0.0.0", METRICS_PORT), MetricsHandler)
    print(f"Starting metrics server on port {METRICS_PORT}...")
    server.serve_forever()


if __name__ == "__main__":
    main()
