import pandas as pd
import matplotlib.pyplot as plt
import os

# List the client counts you measured (update as needed)
client_counts = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]

roles = ['leader', 'follower']
markers = {'leader': 's', 'follower': 'o'}
colors = {'leader': 'black', 'follower': 'red'}

latencies = {role: [] for role in roles}
missing = []

for role in roles:
    for count in client_counts:
        fname = f"{role}_latency_{count}.csv"
        if not os.path.exists(fname):
            missing.append(fname)
            latencies[role].append(None)
            continue
        df = pd.read_csv(fname)
        latencies[role].append(df['latency_ms'].mean())

if missing:
    print("\nWarning! Missing files:", missing)
    print("Graph will skip these points.")

plt.figure(figsize=(8, 5))
for role in roles:
    # Remove points where data is missing
    xs = [x for x, y in zip(client_counts, latencies[role]) if y is not None]
    ys = [y for y in latencies[role] if y is not None]
    plt.plot(xs, ys, marker=markers[role], color=colors[role], label=role.capitalize())

plt.xlabel('#Client')
plt.ylabel('Latency (ms)')
plt.title('ZooKeeper Latency: Leader vs. Follower')
plt.legend()
plt.grid(True)
plt.tight_layout()
plt.savefig("figure5_latency.png", dpi=200)
print("Saved graph to figure5_latency.png")

# Optional: show plot in interactive session
# plt.show()

