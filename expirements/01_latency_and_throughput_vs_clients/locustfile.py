from locust import User, task, between, events
from kazoo.client import KazooClient
import csv
import time
import threading
import os

ZOOKEEPER_HOSTS = "zookeeper.zk-test.svc.cluster.local:2181"
CSV_FILENAME = f"locust_zk_metrics_{os.environ.get('LOCUST_CLIENTS', 'unknown')}.csv"
CSV_LOCK = threading.Lock()

# Ensure the CSV header is written once
def write_csv_header():
    if not os.path.isfile(CSV_FILENAME):
        with open(CSV_FILENAME, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["request_id", "latency_ms", "start_time", "end_time"])

write_csv_header()

class ZookeeperUser(User):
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
        path = f"/node_{self.request_id}_{int(time.time() * 1000)}"
        start = time.time()
        try:
            self.zk.create(path, b"test", ephemeral=True)
            success = True
            exception = None
        except Exception as e:
            success = False
            exception = e
        end = time.time()
        latency_ms = (end - start) * 1000

        # Write to CSV
        with CSV_LOCK:
            with open(CSV_FILENAME, "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([self.request_id, latency_ms, start, end])

        # Fire metrics for Locust UI and CLI reporting
        if success:
            events.request.fire(
                request_type="ZKWRITE",
                name="zk_create",
                response_time=latency_ms,
                response_length=0,
                context=self.environment
            )
        else:
            events.request.fire(
                request_type="ZKWRITE",
                name="zk_create",
                response_time=latency_ms,
                response_length=0,
                exception=exception,
                context=self.environment
            )

