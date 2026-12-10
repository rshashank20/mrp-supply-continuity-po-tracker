"""Static preview image for the README (optional; needs matplotlib)."""
from __future__ import annotations

from pathlib import Path


def build_preview(root: Path, risk, mrp, actions, scorecard) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap

    at_risk = risk[risk.risk_status.isin(["SHORTAGE", "BELOW SAFETY STOCK"])].copy()
    at_risk["tier"] = at_risk.risk_status.ne("SHORTAGE").astype(int)
    at_risk = at_risk.sort_values(["tier", "first_shortage_week", "first_below_safety_week"]).head(14)
    grid, state = [], []
    for pid in at_risk.part_id:
        m = mrp[mrp.part_id == pid].sort_values("week")
        grid.append(m.pab_before_planned.tolist())
        state.append([2 if r.pab_before_planned < 0 else 1 if r.below_safety_stock else 0
                      for r in m.itertuples()])
    fig = plt.figure(figsize=(14, 6.4))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.45, 1], hspace=0.5, wspace=0.55)
    ax = fig.add_subplot(gs[:, 0])
    ax.imshow(state, cmap=ListedColormap(["#d9efdf", "#fde3b5", "#f4a6a6"]), aspect="auto", vmin=0, vmax=2)
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7.5)
    ax.set_xticks(range(12), [f"W{w}" for w in range(1, 13)], fontsize=8)
    ax.set_yticks(range(len(at_risk)), at_risk.part_name, fontsize=8)
    ax.set_title("Shortage heatmap: projected balance by week\n(red = shortage, amber = below safety stock)",
                 fontsize=10, loc="left")
    mix = actions.action_type.value_counts().sort_values()
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.barh(mix.index, mix.values, color="#0f2a44")
    ax2.set_title("Exception actions by type", fontsize=10, loc="left")
    ax2.tick_params(labelsize=8)
    sc = scorecard.sort_values("otif_pct")
    ax3 = fig.add_subplot(gs[1, 1])
    colors = ["#c0392b" if v <= 80 else "#e0a030" if v <= 85 else "#0e7c7b" for v in sc.otif_pct]
    ax3.barh(sc.supplier_name, sc.otif_pct, color=colors)
    ax3.set_xlim(40, 100)
    ax3.set_title("Supplier OTIF % (on time and in full)", fontsize=10, loc="left")
    ax3.tick_params(labelsize=8)
    for a in (ax, ax2, ax3):
        for side in ("top", "right"):
            a.spines[side].set_visible(False)
    out = root / "docs"
    out.mkdir(exist_ok=True)
    fig.savefig(out / "dashboard_preview.png", dpi=120, bbox_inches="tight")
    plt.close(fig)
