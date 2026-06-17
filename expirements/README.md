# ZooKeeper Performance Analysis — MSc Dissertation

**Author:** Athul Rajagopal Menon  
**Programme:** MSc Advanced Computer Science  
**University:** Newcastle University, UK  
**Supervisor:** Dr. Paul Ezhilchelvan  

📄 Full dissertation: [dissertation.pdf](./dissertation.pdf)

---

## Overview

This repository contains the complete experimental code for my Master's
dissertation: *Evaluating ZooKeeper and Exploring Improvements*.

The research benchmarks Apache ZooKeeper's write performance under the Zab
(ZooKeeper Atomic Broadcast) protocol in a cloud-native environment on Azure
Kubernetes Service (AKS). Five controlled experiments were run using Locust
load generators and Kazoo Python clients to measure how latency and throughput
change as client load, cluster size, and request routing vary. The dissertation
also includes a prototype Kubernetes deployment of TreeZab — a hierarchical
extension to Zab designed to reduce the leader communication bottleneck.

---

## Key Findings

- Throughput saturates at ~55–60 concurrent clients on a 3-node cluster;
  beyond this, latency grows steeply while throughput flattens
- Followers consistently experience higher write latency than the leader,
  with the gap widening sharply beyond 40 concurrent clients
- Larger clusters (7 nodes) show worse latency and lower throughput than
  smaller clusters (5 nodes) under heavy load — adding servers hurts
  performance because the leader must coordinate more ACKs per write
- Leader outgoing message traffic grows from 4x per write (3-node) to 8x
  (5-node) to 12x (7-node), confirming the leader as the primary bottleneck

---

## Repository Structure
zookeeper-performance-analysis/

├── experiments/          5 load-testing experiments with plot scripts

│   ├── 01_latency_and_throughput_vs_clients/

│   ├── 02_leader_vs_follower_latency/

│   ├── 03_5node_vs_7node_latency/

│   ├── 04_5node_vs_7node_throughput/

│   └── 05_zab_traffic_flow/

├── treezab-k8s/          Kubernetes manifests for custom ZK StatefulSet

├── results/              Graphs generated from experiment runs

├── dissertation.pdf      Full dissertation document

└── requirements.txt      Python dependencies

---

## Setup

```bash
pip install -r requirements.txt
```

---

## Experiments

All experiments use **Locust** for load generation and **Kazoo** as the Python
ZooKeeper client. Each experiment creates ephemeral znodes, records per-request
latency to CSV, trims the first and last 10% of data to remove warmup and
cooldown noise, then plots results using Matplotlib and Pandas.

**Common environment variables across all experiments:**

| Variable | Description |
|---|---|
| `ZOOKEEPER_HOSTS` | ZooKeeper connection string, e.g. `10.x.x.x:2181` |
| `LEADER_HOST` | Leader node IP:port for cluster size experiments |
| `LOCUST_CLIENTS` | Number of concurrent users for the run |
| `NODES` | Cluster size (3, 5, or 7) — used for CSV filename labelling |

---

### Experiment 1 — Latency and Throughput vs Client Count

`experiments/01_latency_and_throughput_vs_clients/`

Measures write latency (ms) and throughput (ops/sec) as concurrent clients
scale from 5 to 90 on a 3-node AKS cluster. Produces a dual-axis graph showing
the saturation knee at approximately 55–60 clients, where throughput flattens
but latency continues to climb.

```bash
export ZOOKEEPER_HOSTS="<leader-ip>:2181"
export LOCUST_CLIENTS=30
locust -f experiments/01_latency_and_throughput_vs_clients/locustfile.py \
  --headless -u $LOCUST_CLIENTS -r 5 -t 300s
python experiments/01_latency_and_throughput_vs_clients/plot_graph.py
```

![Latency and Throughput vs Clients](results/fig4_latency_throughput_vs_clients.png)

---

### Experiment 2 — Leader vs Follower Write Latency

`experiments/02_leader_vs_follower_latency/`

Runs identical write workloads directed separately at the Leader node and at a
Follower node, using the `ZK_ROLE` environment variable. Follower writes require
an extra round-trip through the leader before committing, causing measurably
higher latency. Clients scale from 5 to 60.

```bash
# Run against leader
export ZOOKEEPER_HOSTS="<leader-ip>:2181"
export ZK_ROLE=leader
locust -f experiments/02_leader_vs_follower_latency/locustfile.py \
  --headless -u 30 -r 5 -t 300s

# Run against follower
export ZOOKEEPER_HOSTS="<follower-ip>:2181"
export ZK_ROLE=follower
locust -f experiments/02_leader_vs_follower_latency/locustfile.py \
  --headless -u 30 -r 5 -t 300s

python experiments/02_leader_vs_follower_latency/plot_graph.py
```

![Leader vs Follower Latency](results/fig5_leader_vs_follower_latency.png)

---

### Experiment 3 — 5-Node vs 7-Node Leader Latency

`experiments/03_5node_vs_7node_latency/`

Compares average leader write latency across 5-node and 7-node ZooKeeper
ensembles under equivalent client loads (5–60 clients). Demonstrates that
a 7-node cluster has higher latency than a 5-node cluster under heavy load,
due to increased quorum acknowledgment requirements per write.

```bash
export LEADER_HOST="<leader-ip>:2181"
export NODES=5
export LOCUST_CLIENTS=20
locust -f experiments/03_5node_vs_7node_latency/locustfile.py \
  --headless -u $LOCUST_CLIENTS -r 5 -t 300s
# Repeat with NODES=7 against a 7-node cluster
python experiments/03_5node_vs_7node_latency/plot_latency.py
```

> Output graph not included in results — the plot script exists and data was
> collected, but the PNG was not saved during experimentation. See the
> dissertation PDF (Section 3.3) for the full analysis and graph.

---

### Experiment 4 — 5-Node vs 7-Node Leader Throughput

`experiments/04_5node_vs_7node_throughput/`

Compares write throughput (ops/sec) across 5-node and 7-node ensembles. The
7-node cluster plateaus at a lower throughput ceiling than the 5-node cluster
at higher client loads, confirming that scaling up a Zab cluster does not
improve write throughput.

```bash
export LEADER_HOST="<leader-ip>:2181"
export NODES=5
export LOCUST_CLIENTS=20
locust -f experiments/04_5node_vs_7node_throughput/locustfile.py \
  --headless -u $LOCUST_CLIENTS -r 5 -t 300s
# Repeat with NODES=7
python experiments/04_5node_vs_7node_throughput/plot_all.py
```

![5-Node vs 7-Node Throughput](results/fig7_5v7_throughput.png)

---

### Experiment 5 — ZAB Protocol Traffic at the Leader

`experiments/05_zab_traffic_flow/`

Models and measures incoming (ACK) and outgoing (Propose + Commit) message
traffic at the leader per write, across 3, 5, and 7-node clusters under 60
concurrent clients. Outgoing traffic grows from 4x per write at 3 nodes to
8x at 5 nodes to 12x at 7 nodes, quantifying the leader network bottleneck.

```bash
export LEADER_HOST="<leader-ip>:2181"
export NODES=3
export LOCUST_CLIENTS=60
locust -f experiments/05_zab_traffic_flow/locustfile.py \
  --headless -u $LOCUST_CLIENTS -r 5 -t 120s
# Repeat for NODES=5 and NODES=7
python experiments/05_zab_traffic_flow/plot_graph.py
```

![ZAB Leader Traffic](results/fig8_zab_traffic.png)

---

## TreeZab Kubernetes Deployment

`treezab-k8s/`

Manifests to deploy a custom-built ZooKeeper image on Kubernetes in the
`treezab` namespace. TreeZab is a hierarchical extension to Zab that routes
proposals through a tree of followers rather than direct leader broadcast,
reducing the leader's fan-out at scale.

The custom Docker image (`athul07/treezab-zookeeper`) is built from a modified
fork of Apache ZooKeeper with changes to `Leader.java`, `LearnerHandler.java`,
and `QuorumPeer.java` to support tree-based proposal forwarding and aggregated
ACK paths.

| File | Purpose |
|---|---|
| `treezab-cm.yaml` | ConfigMap with `zoo.cfg` — tick time, peer addresses, 4-letter commands |
| `treezab-sts.yaml` | StatefulSet: 3 replicas, podAntiAffinity, InitContainer sets `myid`, probes on port 2181 |
| `treezab-svc.yaml` | Headless service for stable DNS-based peer discovery |

```bash
kubectl create namespace treezab
kubectl apply -f treezab-k8s/treezab-svc.yaml
kubectl apply -f treezab-k8s/treezab-cm.yaml
kubectl apply -f treezab-k8s/treezab-sts.yaml
```

```bash
# Run load test against deployed TreeZab cluster
export ZOOKEEPER_HOSTS="treezab-zookeeper-0.treezab-zookeeper.treezab.svc.cluster.local:2181"
export LOCUST_CLIENTS=30
locust -f treezab-k8s/locustfile.py --headless -u $LOCUST_CLIENTS -r 5 -t 60s
```