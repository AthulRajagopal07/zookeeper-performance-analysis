from locust import User, task, between, events
from kazoo.client import KazooClient
from kazoo.exceptions import NodeExistsError, ConnectionLoss, ConnectionClosedError
import csv
import os
import time
import threading
import random
import string

# CONFIGURATION FROM ENVIRONMENT
LEADER_HOST = os.environ.get("LEADER_HOST", "localhost:2181")
NODES = int(os.environ.get("NODES", "3"))  # Total cluster nodes
LOCUST_CLIENTS = os.environ.get('LOCUST_CLIENTS', 'unknown')
CSV_FILENAME = f"zab_leader_traffic_{NODES}nodes_{LOCUST_CLIENTS}.csv"
CSV_LOCK = threading.Lock()

# Protocol message calculation per write (ZAB)
def per_write_messages(node_count):
    outgoing = 2 * (node_count - 1)  # Propose + Commit sent to followers
    incoming = (node_count - 1)      # Ack received from followers
    return incoming, outgoing

# Write CSV header once
def write_csv_header():
    if not os.path.isfile(CSV_FILENAME):
        with open(CSV_FILENAME, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["total_writes", "total_incoming", "total_outgoing", "nodes", "leader_host"])
write_csv_header()

def random_suffix(length=6):
    # Random string
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

class ZookeeperTrafficUser(User):
    wait_time = between(0.01, 0.05)

    def on_start(self):
        self.zk = KazooClient(hosts=LEADER_HOST)
        self.zk.start()
        self.writes_sent = 0
        self.incoming_msgs = 0
        self.outgoing_msgs = 0
        self.protocol_in, self.protocol_out = per_write_messages(NODES)

    def on_stop(self):
        # Final output of aggregated counts
        with CSV_LOCK:
            with open(CSV_FILENAME, "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    self.writes_sent,
                    self.incoming_msgs,
                    self.outgoing_msgs,
                    NODES,
                    LEADER_HOST
                ])
        self.zk.stop()

    @task
    def zk_create(self):
        max_retries = 3
        for attempt in range(max_retries):
            # Use a unique path per request
            unique_path = f"/fig8_{int(time.time() * 1000)}_{random_suffix()}"
            try:
                self.zk.create(unique_path, b"test", ephemeral=True)
                self.writes_sent += 1
                self.incoming_msgs += self.protocol_in
                self.outgoing_msgs += self.protocol_out
                # Only count successful creates
                events.request.fire(
                    request_type="FIG8_WRITE",
                    name="zk_create",
                    response_time=0,
                    response_length=0,
                    context=self.environment
                )
                break  # Success, stop retrying
            except NodeExistsError:
                # Should not happen with unique path, but if it does just ignore and do not count as failure
                pass
            except (ConnectionLoss, ConnectionClosedError) as e:
                if attempt < max_retries - 1:
                    time.sleep(0.05)  # Wait briefly before retrying
                    continue
                # Final attempt, report as failure
                events.request.fire(
                    request_type="FIG8_WRITE",
                    name="zk_create",
                    response_time=0,
                    response_length=0,
                    exception=e,
                    context=self.environment
                )
            except Exception as e:
                # Report all other exceptions
                events.request.fire(
                    request_type="FIG8_WRITE",
                    name="zk_create",
                    response_time=0,
                    response_length=0,
                    exception=e,
                    context=self.environment
                )
                break

