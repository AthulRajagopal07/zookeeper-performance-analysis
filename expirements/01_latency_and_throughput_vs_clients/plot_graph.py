import pandas as pd
import matplotlib.pyplot as plt

def analyze_csv(csv_path):
    df = pd.read_csv(csv_path)
    total = len(df)
    if total < 10:
        filtered = df
    else:
        start = int(total * 0.1)
        end = int(total * 0.9)
        filtered = df.iloc[start:end]
    mean_latency = filtered['latency_ms'].mean()
    # Adjust time_window calculation if needed
    if 'end_time' in filtered.columns and 'start_time' in filtered.columns:
        time_window = filtered['end_time'].iloc[-1] - filtered['start_time'].iloc[0]
    elif 'timestamp' in filtered.columns:
        time_window = filtered['timestamp'].iloc[-1] - filtered['timestamp'].iloc[0]
    else:
        time_window = 1
    throughput = len(filtered) / time_window if time_window > 0 else float('nan')
    print(f"Filtered requests used for analysis: {len(filtered)}")
    print(f"Average latency (ms): {mean_latency:.2f}")
    print(f"Throughput (ops/sec): {throughput:.2f}")
    return mean_latency, throughput

client_counts = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90]
latencies = []
throughputs = []
for clients in client_counts:
    mean_latency, throughput = analyze_csv(f'locust_zk_metrics_{clients}.csv')
    latencies.append(mean_latency)
    throughputs.append(throughput)

fig, ax1 = plt.subplots()
ax1.plot(client_counts, latencies, 's-', color='black', label='Latency (ms)')
ax1.set_xlabel('Number of Clients')
ax1.set_ylabel('Latency (ms)', color='black')
ax2 = ax1.twinx()
ax2.plot(client_counts, throughputs, 'o-', color='red', label='Throughput (ops/sec)')
ax2.set_ylabel('Throughput (ops/sec)', color='red')
plt.title('Zookeeper Performance: Latency and Throughput vs Number of Clients')
fig.legend(loc='upper left')
plt.tight_layout()
plt.savefig("zookeeper_performance.png")
plt.show()

