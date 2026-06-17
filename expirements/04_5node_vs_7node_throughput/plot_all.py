import pandas as pd
import matplotlib.pyplot as plt
import glob
import re

# Step 1: Aggregate throughput data (central 80%)
summary_rows = []

for fname in glob.glob("locust_zk_leader_throughput_*.csv"):
    df = pd.read_csv(fname)
    if df.empty:
        continue
    # Extract number of clients and server count from filename
    m = re.match(r".*_(\d+)_nodes(\d+).csv", fname)
    if m:
        num_clients = int(m.group(1))
        server_count = int(m.group(2))
    else:
        num_clients = server_count = None
    # Consider only successful requests
    df_success = df[df['success'] == 1].copy()
    if df_success.empty:
        continue
    # Sort by timestamp for trimming
    df_success = df_success.sort_values('timestamp')
    n = len(df_success)
    trim = int(n * 0.10)
    if n < 10:
        df_central = df_success
    else:
        df_central = df_success.iloc[trim: n - trim]
    if df_central.empty:
        continue
    successful_requests = df_central.shape[0]
    start = df_central['timestamp'].min()
    end = df_central['timestamp'].max()
    run_duration = end - start
    if run_duration <= 0:
        continue
    throughput = successful_requests / run_duration
    summary_rows.append({
        'server_count': server_count,
        'num_clients': num_clients,
        'throughput': throughput
    })

summary_df = pd.DataFrame(summary_rows)
summary_df = summary_df.sort_values(['server_count', 'num_clients'])
summary_df.to_csv('zk_throughput_summary.csv', index=False)
print("Aggregated summary saved to zk_throughput_summary.csv")

# Step 2: Plot
plt.figure(figsize=(7,6))
markers = {5: 's', 7: 'o'}
colors = {5: 'black', 7: 'red'}

for server_count in sorted(summary_df['server_count'].unique()):
    subset = summary_df[summary_df['server_count']==server_count]
    plt.plot(subset['num_clients'], subset['throughput'],
             marker=markers.get(server_count, 'x'),
             color=colors.get(server_count, 'blue'),
             label=f"#Server={server_count}")

plt.xlabel("#Client")
plt.ylabel("Throughput (/sec)")
plt.legend()
plt.grid()
plt.title("Zookeeper Leader Throughput vs Clients (central 80%)")
plt.tight_layout()
plt.savefig("zk_throughput_5v7_combined.png", dpi=300)
plt.show()

