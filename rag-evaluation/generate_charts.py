import matplotlib.pyplot as plt
import pandas as pd
import numpy as np

# Load real results
comp_df = pd.read_csv("c:/Users/91772/nulti_chatbot/rag-evaluation/results/experiment_comparison.csv")
print("Loaded comparison metrics:")
print(comp_df.to_string(index=False))

# Create 3-panel figure
fig, axes = plt.subplots(1, 3, figsize=(18, 5))
plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")

# Panel 1: Grounding & Quality Metrics
metrics = ["Grounding Pass Rate", "Mean Score (x100)", "Appropriate Fallback"]
base_vals = [96.0, 97.0, 100.0]
guard_vals = [100.0, 98.9, 100.0]
x = np.arange(len(metrics))
width = 0.35

rects1 = axes[0].bar(x - width/2, base_vals, width, label="Baseline RAG", color="#3498db")
rects2 = axes[0].bar(x + width/2, guard_vals, width, label="Guarded RAG", color="#2ecc71")
axes[0].set_ylabel("Percentage (%)", fontsize=11)
axes[0].set_title("Grounding & Quality Comparison", fontsize=13, fontweight="bold")
axes[0].set_xticks(x)
axes[0].set_xticklabels(metrics, fontsize=10)
axes[0].set_ylim(0, 115)
axes[0].legend(loc="lower right")

for r in rects1:
    axes[0].annotate(f"{r.get_height():.1f}%", xy=(r.get_x() + r.get_width()/2, r.get_height()), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)
for r in rects2:
    axes[0].annotate(f"{r.get_height():.1f}%", xy=(r.get_x() + r.get_width()/2, r.get_height()), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)

# Panel 2: Latency Comparison (Trade-off)
lat_labels = ["Mean Latency", "P95 Latency"]
base_lat = [5.57, 8.85]
guard_lat = [15.58, 24.26]
x2 = np.arange(len(lat_labels))

rects3 = axes[1].bar(x2 - width/2, base_lat, width, label="Baseline RAG", color="#f39c12")
rects4 = axes[1].bar(x2 + width/2, guard_lat, width, label="Guarded RAG", color="#e74c3c")
axes[1].set_ylabel("Seconds", fontsize=11)
axes[1].set_title("Latency Overhead (Safety Trade-off)", fontsize=13, fontweight="bold")
axes[1].set_xticks(x2)
axes[1].set_xticklabels(lat_labels, fontsize=10)
axes[1].set_ylim(0, 30)
axes[1].legend(loc="upper left")

for r in rects3:
    axes[1].annotate(f"{r.get_height():.2f}s", xy=(r.get_x() + r.get_width()/2, r.get_height()), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)
for r in rects4:
    axes[1].annotate(f"{r.get_height():.2f}s", xy=(r.get_x() + r.get_width()/2, r.get_height()), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)

# Panel 3: Hallucination Risk vs Retries
risk_labels = ["Hallucinated / Unsupported", "Retry Rate"]
base_risk = [4.0, 0.0]
guard_risk = [0.0, 2.0]
x3 = np.arange(len(risk_labels))

rects5 = axes[2].bar(x3 - width/2, base_risk, width, label="Baseline RAG", color="#9b59b6")
rects6 = axes[2].bar(x3 + width/2, guard_risk, width, label="Guarded RAG", color="#1abc9c")
axes[2].set_ylabel("Percentage (%)", fontsize=11)
axes[2].set_title("Hallucination Risk Reduction", fontsize=13, fontweight="bold")
axes[2].set_xticks(x3)
axes[2].set_xticklabels(risk_labels, fontsize=10)
axes[2].set_ylim(0, 10)
axes[2].legend(loc="upper right")

for r in rects5:
    axes[2].annotate(f"{r.get_height():.1f}%", xy=(r.get_x() + r.get_width()/2, r.get_height()), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)
for r in rects6:
    axes[2].annotate(f"{r.get_height():.1f}%", xy=(r.get_x() + r.get_width()/2, r.get_height()), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)

plt.tight_layout()
chart_path = "c:/Users/91772/nulti_chatbot/rag-evaluation/results/comparison_charts.png"
plt.savefig(chart_path, dpi=150)
print(f"Comparison charts saved successfully to: {chart_path}")
