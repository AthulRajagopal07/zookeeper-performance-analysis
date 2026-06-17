# locustfile.py (debug edition)

import os, time, csv, socket, threading, logging
from locust import User, task, between, events
from kazoo.client import KazooClient
from kazoo.retry import KazooRetry
from kazoo.handlers.threading import SequentialThreadingHandler
try:
    from kazoo.handlers.gevent import SequentialGeventHandler
except Exception:
    SequentialGeventHandler = None

# ----------------------------
# Logging (turn Kazoo to DEBUG)
# ----------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# Force Kazoo to DEBUG regardless of LOG_LEVEL
for n in ("kazoo", "kazoo.client", "kazoo.handlers", "kazoo.protocol.connection", "kazoo.recipe", "kazoo.state"):
    logging.getLogger(n).setLevel(logging.DEBUG)

log = logging.getLogger("locustfile")

# ----------------------------
# Config
# ----------------------------
CSV_PREFIX = os.environ.get("CSV_PREFIX", "treezab")

ZOOKEEPER_HOSTS = (
    os.environ.get("ZOOKEEPER_HOSTS")
    or os.environ.get("LEADER_HOST")
    or "treezab-zookeeper-0.treezab-zookeeper.treezab.svc.cluster.local:2181"
)

ZK_HANDLER = os.getenv("ZK_HANDLER", "threading").lower()   # "threading" (default) or "gevent"
ZK_USE_SSL = os.getenv("ZK_USE_SSL", "false").lower() in ("1", "true", "yes")
ZK_SESSION_TIMEOUT = float(os.getenv("ZK_SESSION_TIMEOUT", "20.0"))   # seconds
ZK_START_TIMEOUT   = float(os.getenv("ZK_START_TIMEOUT", "10.0"))     # seconds

CSV_FILENAME = f"locust_{CSV_PREFIX}_metrics_{os.environ.get('LOCUST_CLIENTS','unknown')}.csv"
CSV_LOCK = threading.Lock()

def write_csv_header():
    if not os.path.isfile(CSV_FILENAME):
        with open(CSV_FILENAME, "w", newline="") as f:
            csv.writer(f).writerow(["request","request_id","latency_ms","start_time","end_time","ok","error"])
write_csv_header()

def _first_host_port(hosts_str: str):
    first = hosts_str.split(",")[0].strip()
    h, p = first.rsplit(":", 1)
    return h, int(p)

def _fourlw(host, port, cmd="ruok", timeout=2.0):
    """Send a ZooKeeper four-letter word (e.g., ruok, srvr) to host:port."""
    start = time.time()
    data = None
    err = None
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(timeout)
            s.sendall((cmd + "\n").encode("ascii"))
            data = s.recv(1024)
    except Exception as e:
        err = e
    finally:
        end = time.time()
        latency_ms = (end - start) * 1000.0
        events.request.fire(
            request_type="ZK4LW", name=f"fourlw_{cmd}",
            response_time=latency_ms, response_length=len(data or b""),
            exception=err,
        )
        if err:
            log.warning("fourlw %s to %s:%s failed: %s", cmd, host, port, err)
        else:
            log.info("fourlw %s to %s:%s -> %r", cmd, host, port, data)
        return (data.decode("utf-8", "ignore") if data else ""), err

def _make_handler():
    if ZK_HANDLER.startswith("g") and SequentialGeventHandler is not None:
        log.info("Using Kazoo SequentialGeventHandler")
        return SequentialGeventHandler()
    else:
        if ZK_HANDLER.startswith("g") and SequentialGeventHandler is None:
            log.warning("ZK_HANDLER=gevent requested, but gevent handler not available; falling back to threading")
        log.info("Using Kazoo SequentialThreadingHandler")
        return SequentialThreadingHandler()

def _new_client():
    return KazooClient(
        hosts=ZOOKEEPER_HOSTS,
        randomize_hosts=False,          # leader-centric if a single host is provided
        handler=_make_handler(),
        timeout=ZK_SESSION_TIMEOUT,
        use_ssl=ZK_USE_SSL,
        connection_retry=KazooRetry(max_tries=-1, delay=0.2, backoff=2, max_delay=2),
        command_retry=KazooRetry(max_tries=3, delay=0.1, backoff=2, max_delay=1),
    )

class ZookeeperDebugUser(User):
    wait_time = between(0.05, 0.2)

    def on_start(self):
        self.request_id = 0
        self.zk = None

        log.info("=== ZK client debug start ===")
        log.info("hosts=%s handler=%s ssl=%s session_timeout=%s start_timeout=%s",
                 ZOOKEEPER_HOSTS, ZK_HANDLER, ZK_USE_SSL, ZK_SESSION_TIMEOUT, ZK_START_TIMEOUT)

        # Quick four-letter health (same path your client will use)
        h, p = _first_host_port(ZOOKEEPER_HOSTS)
        _fourlw(h, p, "ruok", timeout=2.0)
        _fourlw(h, p, "srvr", timeout=2.0)  # includes Mode/Latency/Connections if readable

        # Try to connect once at start
        self._connect_once()

        # If connected, prep a namespace
        if getattr(self, "zk", None) and self.zk.connected:
            try:
                self.zk.ensure_path("/_locust")
            except Exception as e:
                log.warning("ensure_path failed: %s", e)

    def _connect_once(self):
        start = time.time()
        ok = True
        err = None
        try:
            self.zk = _new_client()
            self.zk.start(timeout=ZK_START_TIMEOUT)
        except Exception as e:
            ok = False
            err = e
            self._safe_close()
        end = time.time()
        latency_ms = (end - start) * 1000.0

        events.request.fire(
            request_type="ZK", name="zk_start",
            response_time=latency_ms, response_length=0, exception=err,
        )
        if ok:
            log.info("Connected to ZooKeeper (session established) in %.1f ms", latency_ms)
        else:
            log.error("Kazoo start() failed after %.1f ms: %s", latency_ms, err)

    def _ensure_connected(self):
        if getattr(self, "zk", None) and self.zk.connected:
            return True
        self._safe_close()
        try:
            self.zk = _new_client()
            self.zk.start(timeout=ZK_START_TIMEOUT)
            return self.zk.connected
        except Exception as e:
            self._safe_close()
            events.request.fire(
                request_type="ZK", name="zk_reconnect_failed",
                response_time=0, response_length=0, exception=e,
            )
            log.error("Reconnect failed: %s", e)
            return False

    def _safe_close(self):
        try:
            if getattr(self, "zk", None):
                self.zk.stop()
                self.zk.close()
        except Exception:
            pass
        self.zk = None

    def on_stop(self):
        self._safe_close()

    @task(3)
    def zk_create_ephemeral(self):
        """Create an ephemeral znode (main write path)."""
        if not self._ensure_connected():
            events.request.fire(
                request_type="ZKWRITE", name="zk_create_connecting",
                response_time=0, response_length=0,
                exception=RuntimeError("Not connected"),
            )
            time.sleep(0.2)
            return

        self.request_id += 1
        path = f"/_locust/node_{self.request_id}_{int(time.time()*1000)}"
        start = time.time()
        err = None
        try:
            self.zk.create(path, b"test", ephemeral=True)
        except Exception as e:
            err = e
        end = time.time()
        latency_ms = (end - start) * 1000.0

        with CSV_LOCK:
            with open(CSV_FILENAME, "a", newline="") as f:
                csv.writer(f).writerow(["zk_create", self.request_id, latency_ms, start, end, int(err is None), str(err or "")])

        events.request.fire(
            request_type="ZKWRITE", name="zk_create",
            response_time=latency_ms, response_length=0, exception=err,
        )

    @task(1)
    def zk_handshake_only(self):
        """Connect + close to measure handshake latency explicitly."""
        start = time.time()
        err = None
        ok = True
        client = _new_client()
        try:
            client.start(timeout=ZK_START_TIMEOUT)
        except Exception as e:
            ok = False
            err = e
        finally:
            try:
                client.stop(); client.close()
            except Exception:
                pass
        end = time.time()
        latency_ms = (end - start) * 1000.0

        with CSV_LOCK:
            with open(CSV_FILENAME, "a", newline="") as f:
                csv.writer(f).writerow(["zk_handshake", 0, latency_ms, start, end, int(ok), str(err or "")])

        events.request.fire(
            request_type="ZK", name="zk_handshake",
            response_time=latency_ms, response_length=0, exception=err,
        )

    @task(1)
    def zk_fourlw_ruok(self):
        """Raw RUOK over TCP from this client (no Kazoo) every so often."""
        h, p = _first_host_port(ZOOKEEPER_HOSTS)
        _fourlw(h, p, "ruok", timeout=1.5)

