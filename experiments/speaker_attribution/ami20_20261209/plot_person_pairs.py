"""One dot per official person or saved system speaker, with categorical layout."""

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


BASE = Path(__file__).resolve().parent
RESULTS = BASE / "meeting-results"
OUT = BASE / "meeting-figures"
BLUE = "#4a7db3"
GREEN = "#5f9f7a"
GRAY = "#7a8089"
INK = "#2f3437"


def read(name):
    with (RESULTS / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def draw(ax, people, speakers):
    meetings = sorted({row["meeting"] for row in people})
    official_points, system_points, links = [], [], []
    for x, meeting in enumerate(meetings):
        official = sorted((r for r in people if r["meeting"] == meeting), key=lambda r: r["agent"])
        predicted = sorted((r for r in speakers if r["meeting"] == meeting), key=lambda r: r["system_speaker"])
        rows = {r["person"]: len(official) - 1 - i for i, r in enumerate(official)}
        for person in official:
            y = rows[person["person"]]
            official_points.append({"meeting": meeting, "person": person["person"],
                                    "agent": person["agent"], "x": x - 0.2, "y": y})
            matching = [r for r in predicted if r["true_person"] == person["person"]]
            offsets = np.linspace(-0.17, 0.17, len(matching)) if len(matching) > 1 else [0.0]
            for speaker, offset in zip(matching, offsets):
                py = y + float(offset)
                system_points.append({"meeting": meeting, "system_speaker": speaker["system_speaker"],
                                      "dominant_person": speaker["true_person"], "x": x + 0.2, "y": py})
                links.append({"meeting": meeting, "person": person["person"],
                              "system_speaker": speaker["system_speaker"]})
                ax.plot([x - 0.2, x + 0.2], [y, py], color=GRAY, linewidth=1.1, alpha=0.7, zorder=1)
        for i, speaker in enumerate(r for r in predicted if r["true_person"] not in rows):
            system_points.append({"meeting": meeting, "system_speaker": speaker["system_speaker"],
                                  "dominant_person": None, "x": x + 0.2, "y": -0.5 - 0.4 * i})
    for points, color, label in ((official_points, GREEN, "Official person"),
                                  (system_points, BLUE, "System speaker")):
        ax.scatter([p["x"] for p in points], [p["y"] for p in points],
                   s=38, color=color, edgecolor=INK, linewidth=0.65, zorder=2, label=label)
    ax.set_xticks(range(len(meetings)), meetings, rotation=50, ha="right", fontsize=9)
    ax.set_xlabel("Meeting")
    ax.set_xlim(-0.65, len(meetings) - 0.35)
    ax.set_ylim(min(p["y"] for p in official_points + system_points) - 0.5,
                max(p["y"] for p in official_points + system_points) + 0.5)
    ax.set_yticks([])
    ax.set_ylabel("")
    ax.spines[["left", "right", "top"]].set_visible(False)
    ax.spines["bottom"].set_color(INK)
    ax.tick_params(axis="x", colors=INK)
    ax.legend(ncol=2, frameon=False, loc="lower right", bbox_to_anchor=(1, 1.01), fontsize=10)
    return official_points, system_points, links


def main():
    plt.rcParams.update({"font.family": "Arial", "font.size": 10,
                         "text.color": INK, "axes.labelcolor": INK,
                         "svg.fonttype": "none", "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(15, 4.2), layout="constrained")
    people, speakers = read("people.csv"), read("meeting_mapping.csv")
    official_points, system_points, links = draw(ax, people, speakers)
    assert len(official_points) == len(people) == 80
    assert len(system_points) == len(speakers) == 82
    assert len({(p["meeting"], p["person"]) for p in official_points}) == 80
    assert len({(p["meeting"], p["system_speaker"]) for p in system_points}) == 82
    assert not ax.get_yticks().size and not ax.get_ylabel() and not ax.get_title()
    OUT.mkdir(exist_ok=True)
    for suffix in ("png", "svg", "pdf"):
        fig.savefig(OUT / f"person_pairs.{suffix}", dpi=240, bbox_inches="tight")
    fig.savefig(OUT / "overview.png", dpi=240, bbox_inches="tight")
    plt.close(fig)
    (OUT / "person_pairs_layout.json").write_text(json.dumps({
        "vertical_position": "categorical layout only; no numerical meaning",
        "link_meaning": "dominant official identity from existing reference-word time overlap; no voice inference",
        "official_points": official_points, "system_points": system_points, "links": links,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved person_pairs: {len(official_points)} official dots, {len(system_points)} system dots, {len(links)} links")


if __name__ == "__main__":
    main()
