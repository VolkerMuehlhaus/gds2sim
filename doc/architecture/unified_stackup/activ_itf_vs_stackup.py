"""The bottom of the SG13G2 stack: IHP PDK sg13g2_typ.itf against SG13G2_FEM_FDTD_300um.xml (2026-12-21, with the
field oxide under the resistors).
Run: python activ_itf_vs_stackup.py, writes activ_itf_vs_stackup.png next to it."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ZMIN, ZMAX = -0.62, 1.62
fig, axes = plt.subplots(1, 2, figsize=(13, 7.2), sharey=True, gridspec_kw={"wspace": 0.06})
fig.patch.set_facecolor("white")

OX, FOX, NIT, TRENCH, SI = "#fff7c2", "#fbe9a6", "#c9c3f2", "#f4c7a1", "#c7d3e0"
ACTIV, POLY, M1 = "#62c462", "#d9534f", "#39a0e0"

def layer(ax, z0, z1, color, label=None, x0=0, x1=10, edge="#9a9a9a", lw=0.6, ls="-", text_color="#333",
          size=10, tx=None, ha="center", **kw):
    ax.add_patch(Rectangle((x0, z0), x1 - x0, z1 - z0, facecolor=color, edgecolor=edge, linewidth=lw, linestyle=ls, **kw))
    if label:
        ax.text(tx if tx is not None else (x0 + x1) / 2, (z0 + z1) / 2, label, ha=ha, va="center", fontsize=size,
                color=text_color)

def frame(ax, title):
    ax.set_xlim(0, 10); ax.set_ylim(ZMIN, ZMAX); ax.set_xticks([])
    ax.set_title(title, fontsize=14, fontweight="bold", pad=12)
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)

# ---------------------------------------------------------------- ITF
ax = axes[0]
frame(ax, "IHP PDK  (sg13g2_typ.itf)")
layer(ax, ZMIN, -0.4, SI, "substrate", text_color="#445")
layer(ax, -0.4, 0.0, TRENCH, "Trench  0.4 µm,  εr 8.85", edge="#c0703a", lw=1.6)
layer(ax, 0.0, 0.4, FOX, "fox  εr 3.95", tx=5.3, ha="left")
layer(ax, 0.4, 0.45, NIT, "nitride 0.05 µm,  εr 6.5", size=8.5, tx=0.3, ha="left")
layer(ax, 0.45, 1.04, OX, "dummyOx  εr 4.1", tx=0.3, ha="left")
layer(ax, 1.04, ZMAX, OX)
ax.text(0.3, 1.54, "ox1  εr 4.1", va="center", fontsize=10, color="#333")
layer(ax, 0.0, 0.398, ACTIV, "Activ  0.398 µm", x0=0.6, x1=4.2, edge="#2e7d32", lw=1.2, text_color="white")
layer(ax, 0.4, 0.56, POLY, "GatPoly  0.16 µm", x0=5.6, x1=9.2, edge="#8b1e1a", lw=1.2, text_color="white", size=9.5)
layer(ax, 1.04, 1.46, M1, "Metal1  0.42 µm", x0=0.6, x1=9.4, edge="#1d5f8a", lw=1.2, text_color="white")

# ---------------------------------------------------------------- stackup
ax = axes[1]
frame(ax, "Unified stackup  (SG13G2_FEM_FDTD_300um)")
layer(ax, ZMIN, 0.0, SI, "EPI  (silicon, εr 11.9)", edge="#5b7fa6", lw=1.6, text_color="#223")
layer(ax, 0.0, ZMAX, OX)
ax.text(0.3, 0.75, "SiO2  εr 4.1,  k 1.1 W/(m K)", va="center", fontsize=10, color="#333")
ax.text(0.3, 1.54, "SiO2  εr 4.1", va="center", fontsize=10, color="#333")
# field oxide only under the resistors: the derived layer FOX = resistor layers grown by 2 um
layer(ax, 0.0, 0.4, FOX, x0=4.9, x1=9.9, edge="#b8902a", lw=1.2)
ax.text(7.4, 0.2, "FOX_below_RES  εr 3.95,  k 1.4", ha="center", va="center", fontsize=9, color="#5a4300")
layer(ax, 0.0, 0.4, ACTIV, "Activ  0.4 µm", x0=0.6, x1=4.2, edge="#2e7d32", lw=1.2, text_color="white")
layer(ax, 0.4, 0.56, "none", x0=5.6, x1=9.2, edge="#8b1e1a", lw=1.4, ls=(0, (4, 3)))
ax.text(7.4, 0.48, "HEAT_RESISTOR\n(thermal only)", ha="center", va="center", fontsize=8.5, color="#8b1e1a")
ax.plot([5.6, 9.2], [0.4, 0.4], color="#8b1e1a", linewidth=4, solid_capstyle="butt")
ax.text(7.4, 0.34, "RPPD / RSIL / RHIGH sheets", ha="center", va="top", fontsize=8.5, color="#8b1e1a")
layer(ax, 1.04, 1.46, M1, "Metal1  0.42 µm", x0=0.6, x1=9.4, edge="#1d5f8a", lw=1.2, text_color="white")

# ---------------------------------------------------------------- heights and marks
axes[0].set_ylabel("height above the bottom of Activ  [µm]", fontsize=11)
axes[0].set_yticks([-0.4, 0, 0.4, 0.56, 1.04, 1.46])
axes[0].tick_params(axis="y", labelsize=10)
for ax in axes:
    for z in (0.0, 0.4, 0.56, 1.04):
        ax.axhline(z, color="#666", linewidth=0.7, linestyle=(0, (2, 3)), zorder=0.5)

def note(ax, text, z, color):
    ax.annotate(text, xy=(10, z), xytext=(10.25, z), fontsize=10, color=color, va="center", ha="left",
                annotation_clip=False)
note(axes[1], "same heights:\nActiv, poly, Metal1", 0.75, "#2e7d32")
note(axes[1], "differs: ITF has a\n0.4 µm Trench here,\nthe stackup silicon", -0.25, "#c0703a")
note(axes[1], "differs a little:\nfox εr 3.95 only\nunder the resistors\n(+2 µm), SiO2 4.1\nelsewhere, no\nnitride (εr 6.5)", 0.3, "#6a5acd")

fig.text(0.5, 0.015, "Sketch to scale in height (widths not to scale). In ITF a conductor sits at the bottom of the "
         "dielectric listed above it, so Activ is in fox on top of the Trench layer.\nThe unified stackup has fox only where the derived layer FOX (GDS 315: RHIGH, RPPD, RSIL grown by 2 µm) has shapes; a layout without resistors has none.", ha="center", fontsize=9.5,
         color="#555")
fig.subplots_adjust(left=0.07, right=0.84, top=0.9, bottom=0.09)
fig.savefig(os.path.join(os.path.dirname(os.path.abspath(__file__)), "activ_itf_vs_stackup.png"), dpi=130)
print("ok")
