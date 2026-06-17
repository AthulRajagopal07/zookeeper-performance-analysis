from locust import User, task, between, events
from kazoo.client import KazooClient
import os, csv, time, threading, uuid

LEADER_HOST = os.environ["LEADER_HOST"]  # e.g., "10.244.2.218:2181"
CSV_FILENAME = f"locust_zk_leader_throughput_{os.environ.get('LOCUST_CLIENTS','unknown')}_nodes{os.environ.get('NODES','unknown')}.csv"
CSV_LOCK = threading.Lock()

def write_csv_header():
    if not os.path.isfile(CSV_FILENAME):
        with open(CSV_FILENAME, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["request_id", "success", "latency_ms", "timestamp"])

write_csv_header()

class ZookeeperUser(User):
    wait_time = between(0.01, 0.05)
    def on_start(self):
        self.zk = KazooClient(hosts=LEADER_HOST)
        self.zk.start()
        # --- Cleanup logic: delete all leftover /node_* znodes before starting ---
        try:
            children = self.zk.get_children("/")
            for child in children:
                if child.startswith("node_"):
                    zk_path = f"/{child}"
                    try:
                        # Try to delete ephemeral and persistent nodes
                        self.zk.delete(zk_path, recursive=True)
                    except Exception:
                        pass  # Ignore if node already deleted or ephemeral
        except Exception as cleanup_exc:
            print(f"[WARN] Cleanup of /node_* znodes failed: {cleanup_exc}")
        # --- End cleanup logic ---

    def on_stop(self):
        self.zk.stop()

    @task
    def zk_create(self):
        # Use a UUID in the path to make a unique node every time
        unique_id = uuid.uuid4()
        path = f"/node_{unique_id}"
        start = time.time()
        success = 0
        exception = None
        try:
            self.zk.create(path, b"test", ephemeral=True)
            success = 1
        except Exception as e:
            exception = e
        latency_ms = (time.time() - start) * 1000
        now = time.time()
        with CSV_LOCK:
            with open(CSV_FILENAME, "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([str(unique_id), success, latency_ms, now])
        events.request.fire(
            request_type="ZKWRITE",
            name="zk_create",
            response_time=latency_ms,
            response_length=0,
            exception=exception,
            context=self.environment
        )

