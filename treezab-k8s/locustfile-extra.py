from locust import User, task, between, events
from kazoo.client import KazooClient, KazooRetry
from kazoo.handlers.threading import SequentialThreadingHandler
import csv, time, threading, os

# Point to the LEADER only (export LEADER_HOST="pod-or-dns:2181")
ZOOKEEPER_HOSTS = os.environ.get(
    "LEADER_HOST",
    "treezab-zookeeper-0.treezab-zookeeper.treezab.svc.cluster.local:2181"
)

CSV_FILENAME = f"locust_treezab_metrics_{os.environ.get('LOCUST_CLIENTS', 'unknown')}_leader.csv"
CSV_LOCK = threading.Lock()

def write_csv_header():
    if not os.path.isfile(CSV_FILENAME):
        with open(CSV_FILENAME, "w", newline="") as f:
            csv.writer(f).writerow(["request_id", "latency_ms", "start_time", "end_time"])
write_csv_header()

class ZookeeperTreeZabLeaderUser(User):
    wait_time = between(0.01, 0.05)

    def on_start(self):
        # Keep Kazoo off gevent: use threading handler
        retry = KazooRetry(max_tries=-1, delay=0.2, backoff=2, max_delay=5.0, sleep_func=time.sleep)
        self.zk = KazooClient(
            hosts=ZOOKEEPER_HOSTS,
            handler=SequentialThreadingHandler(),
            timeout=10.0,                 # session timeout (sec)
            connection_retry=retry,
            command_retry=retry,
            randomize_hosts=False         # stick to the leader you passed in
        )
        # Give the handshake a little slack on slow starts
        self.zk.start(timeout=15.0)
        self.request_id = 0
        try:
            self.zk.ensure_path("/treezab")
        except Exception:
            pass

    def on_stop(self):
        try:
            self.zk.stop()
        except Exception:
            pass

    @task
    def zk_create(self):
        self.request_id += 1
        path = f"/treezab/node_{self.request_id}_{int(time.time() * 1000)}"
        start = time.time()
        exc = None
        try:
            self.zk.create(path, b"test", ephemeral=True)
        except Exception as e:
            exc = e
        end = time.time()
        latency_ms = (end - start) * 1000.0

        with CSV_LOCK:
            with open(CSV_FILENAME, "a", newline="") as f:
                csv.writer(f).writerow([self.request_id, latency_ms, start, end])

        events.request.fire(
            request_type="ZKWRITE",
            name="zk_create",
            response_time=latency_ms,
            response_length=0,
            exception=exc,
            context=self.environment
        )

