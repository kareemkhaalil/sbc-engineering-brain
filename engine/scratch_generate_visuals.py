import matplotlib.pyplot as plt
import json
from pathlib import Path
from mpl_toolkits.mplot3d import Axes3D

# 1. Pareto Front Plot for PRJ-003
p3_file = Path("04_Projects/PRJ-003_Riyadh_Gable_Hangar_20x30/outputs/pareto_front_options.json")
p3_data = json.load(open(p3_file, encoding="utf-8"))
front = p3_data["full_pareto_front"]
rec = p3_data["recommended_options"]

costs = [s["grand_tender_total_sar"] / 1000.0 for s in front]
drifts = [s["max_drift_mm"] for s in front]

fig, ax = plt.subplots(figsize=(10, 6), dpi=200)
ax.plot(drifts, costs, "b-o", alpha=0.6, linewidth=2, markersize=8, label="Non-Dominated Pareto Front (NSGA-II)")

oa = rec["option_a_economy"]["data"]
ob = rec["option_b_balanced"]["data"]
oc = rec["option_c_high_stiffness"]["data"]

cost_a = oa["grand_tender_total_sar"]
cost_b = ob["grand_tender_total_sar"]
cost_c = oc["grand_tender_total_sar"]

ax.scatter([oa["max_drift_mm"]], [cost_a / 1000.0], color="green", s=180, zorder=5,
           label=f"Option A (Economy): {cost_a:,.0f} SAR | {oa['max_drift_mm']} mm")
ax.scatter([ob["max_drift_mm"]], [cost_b / 1000.0], color="orange", s=180, zorder=5,
           label=f"Option B (Balanced): {cost_b:,.0f} SAR | {ob['max_drift_mm']} mm")
ax.scatter([oc["max_drift_mm"]], [cost_c / 1000.0], color="red", s=180, zorder=5,
           label=f"Option C (High-Stiffness): {cost_c:,.0f} SAR | {oc['max_drift_mm']} mm")

ax.axvline(35.0, color="crimson", linestyle="--", linewidth=1.5, label="Code Drift Limit H/200 = 35.0 mm")

ax.set_title("PRJ-003 Riyadh Gable Hangar — Multi-Objective Pareto Optimization\nGrand Tender Total (SAR) vs Lateral Wind Drift (mm)", fontsize=12, fontweight="bold", pad=12)
ax.set_xlabel("Lateral Wind Drift (mm) [Lower is Stiffer]", fontsize=11, fontweight="bold")
ax.set_ylabel("Grand Tender Total (Thousand SAR) [Lower is Cheaper]", fontsize=11, fontweight="bold")
ax.grid(True, linestyle="--", alpha=0.5)
ax.legend(frameon=True, fontsize=9, loc="upper right")
plt.tight_layout()

out_p3 = Path("04_Projects/PRJ-003_Riyadh_Gable_Hangar_20x30/outputs/plots/04_Pareto_Front_Optimization.png")
out_p3.parent.mkdir(parents=True, exist_ok=True)
plt.savefig(out_p3)
plt.close()
print("Generated:", out_p3)

# 2. 3D Structural RC Frame Plot for PRJ-004
p4_geom = json.load(open("04_Projects/PRJ-004_Jeddah_3Story_RC_Admin/geometry_graph.json", encoding="utf-8"))
fig = plt.figure(figsize=(10, 8), dpi=200)
ax = fig.add_subplot(111, projection="3d")

nodes = p4_geom["nodes"]
# Plot columns (blue lines)
for col in p4_geom["columns"]:
    ni = nodes[str(col["base_node"])]
    nj = nodes[str(col["top_node"])]
    ax.plot([ni["x"], nj["x"]], [ni["y"], nj["y"]], [ni["z"], nj["z"]], "navy", linewidth=2.5)

# Plot beams (green lines)
for bm in p4_geom["main_beams"]:
    ni = nodes[str(bm["node_i"])]
    nj = nodes[str(bm["node_j"])]
    color = "forestgreen" if bm["orientation"] == "X" else "teal"
    ax.plot([ni["x"], nj["x"]], [ni["y"], nj["y"]], [ni["z"], nj["z"]], color, linewidth=2.0)

# Plot base footings (red squares)
base_nodes = [nd for nd in nodes.values() if nd["type"] == "support_fixed"]
bx = [nd["x"] for nd in base_nodes]
by = [nd["y"] for nd in base_nodes]
bz = [nd["z"] for nd in base_nodes]
ax.scatter(bx, by, bz, color="crimson", s=80, marker="s", label="Base Support (12 Footings)")

ax.set_title("PRJ-004 Jeddah 3-Story RC Admin Building (12x10x10.5m)\n3D Structural Model (36 Columns, 51 Beams)", fontsize=12, fontweight="bold", pad=12)
ax.set_xlabel("X (m)", fontsize=10, fontweight="bold")
ax.set_ylabel("Y (m)", fontsize=10, fontweight="bold")
ax.set_zlabel("Z Elevation (m)", fontsize=10, fontweight="bold")
ax.legend(loc="upper right", fontsize=9)
plt.tight_layout()

out_p4 = Path("04_Projects/PRJ-004_Jeddah_3Story_RC_Admin/outputs/plots/01_3D_RC_Structural_Model.png")
out_p4.parent.mkdir(parents=True, exist_ok=True)
plt.savefig(out_p4)
plt.close()
print("Generated:", out_p4)
