from locust import User, task, between
from kazoo.client import KazooClient
import csv
import time
import threading
import os
import uuid

ZOOKEEPER_HOSTS = os.environ["ZOOKEEPER_HOSTS"]
ROLE = os.environ.get("ZK_ROLE", "unknown")
CLIENTS = os.environ.get("LOCUST_CLIENTS", "??")
CSV_FILENAME = f"{ROLE}_latency_{CLIENTS}.csv"
CSV_LOCK = threading.Lock()

def write_csv_header():
    if not os.path.isfile(CSV_FILENAME):
        with open(CSV_FILENAME, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["request_id", "latency_ms", "role", "client_count"])

write_csv_header()

class ZooKeeperUser(User):
    wait_time = between(0.01, 0.05)

    def on_start(self):
        self.zk = KazooClient(hosts=ZOOKEEPER_HOSTS)
        self.zk.start()
        self.request_id = 0

    def on_stop(self):
        self.zk.stop()

    @task
    def zk_create(self):
        self.request_id += 1
        # Use uuid for unique path
        path = f"/node_{ROLE}_{self.request_id}_{uuid.uuid4().hex}"
        start = time.time()
        exception = None
        try:
            self.zk.create(path, b"test", ephemeral=True)
        except Exception as e:
            exception = e
        end = time.time()
        latency_ms = (end - start) * 1000
        with CSV_LOCK:
            with open(CSV_FILENAME, "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([self.request_id, latency_ms, ROLE, CLIENTS])
        self.environment.events.request.fire(
            request_type=f"ZKWRITE-{ROLE}",
            name="zk_create",
            response_time=latency_ms,
            response_length=0,
            exception=exception
        )

