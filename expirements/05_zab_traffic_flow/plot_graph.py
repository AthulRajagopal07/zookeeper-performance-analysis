import matplotlib.pyplot as plt
import csv

files = [
    ("zab_leader_traffic_3nodes_60.csv", 3),
    ("zab_leader_traffic_5nodes_60.csv", 5),
    ("zab_leader_traffic_7nodes_60.csv", 7),
]

node_counts = []
in_values = []
out_values = []

for filename, nodes in files:
    with open(filename, 'r') as f:
        reader = list(csv.DictReader(f))
        n = len(reader)
        if n == 0:
            continue  # Skip if file empty
        start = n // 10
        end = n - n // 10
        middle_rows = reader[start:end]
        if not middle_rows:
            continue
        total_in = 0
        total_out = 0
        total_writes = 0
        for row in middle_rows:
            total_in += int(row['total_incoming'])
            total_out += int(row['total_outgoing'])
            total_writes += int(row['total_writes'])
        # Avoid division by zero
        avg_in = total_in / total_writes if total_writes > 0 else 0
        avg_out = total_out / total_writes if total_writes > 0 else 0
        node_counts.append(nodes)
        in_values.append(avg_in)
        out_values.append(avg_out)

bar_width = 0.35
x = range(len(node_counts))
plt.figure(figsize=(8, 6))
plt.bar(x, in_values, width=bar_width, color='#FDB77A', label='in')
plt.bar([i + bar_width for i in x], out_values, width=bar_width, color='#A9DFAC', label='out', hatch='//')
plt.xlabel('#Server')
plt.ylabel('times')
plt.xticks([i + bar_width / 2 for i in x], node_counts)
plt.legend()
plt.title("Leader's Incoming and Outgoing Traffic vs. #Servers")
plt.tight_layout()
plt.savefig('zookeeper_leader_traffic_fig8.png')
plt.show()

