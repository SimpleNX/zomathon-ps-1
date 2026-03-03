"""
Test Dataset Generator for Dispatch Coordinator
================================================
Generates diverse test scenarios covering edge cases, normal cases,
and stress cases. Outputs a CSV and runs all scenarios through the
dispatch logic, saving results to a summary CSV.
"""

import csv
import random
import time
import threading
from dataclasses import dataclass, field
from typing import List, Optional
from io import StringIO

# ── Reuse core dispatcher logic ──────────────────────────────────────────────

BUFFER        = 2
LATE_TOLERANCE = 3

@dataclass
class Rider:
    rider_id: str
    name: str
    ttr: float
    arrival_delta: float = field(init=False, default=0.0)
    notify_delay:  float = field(init=False, default=0.0)

def compute_assignment(rider: Rider, effective_ready: float) -> None:
    rider.arrival_delta = effective_ready - rider.ttr
    rider.notify_delay  = max(0.0, rider.arrival_delta)

def select_optimal_rider(riders: List[Rider], kpt: float) -> Optional[Rider]:
    effective_ready = kpt + BUFFER
    for r in riders:
        compute_assignment(r, effective_ready)
    candidates = [r for r in riders if r.ttr <= effective_ready + LATE_TOLERANCE]
    if not candidates:
        return None
    candidates.sort(key=lambda r: (abs(r.arrival_delta), -r.arrival_delta))
    return candidates[0]

# ── Dataset Definition ────────────────────────────────────────────────────────

SCENARIO_GROUPS = [

    # ── 1. Baseline (KPT=15, matches original code) ──────────────────────────
    {
        "scenario_id": "S01", "label": "Baseline – Perfect match exists",
        "kpt": 15,
        "riders": [
            ("R001","Alice",5),("R002","Bob",10),("R003","Charlie",15),
            ("R004","Diana",17),("R005","Eve",22)
        ]
    },

    # ── 2. All riders too fast ────────────────────────────────────────────────
    {
        "scenario_id": "S02", "label": "All riders much faster than KPT",
        "kpt": 20,
        "riders": [
            ("R001","Frank",1),("R002","Grace",2),("R003","Henry",3),
            ("R004","Isla",4),("R005","Jack",5)
        ]
    },

    # ── 3. All riders too slow ────────────────────────────────────────────────
    {
        "scenario_id": "S03", "label": "All riders too slow – no valid pick",
        "kpt": 10,
        "riders": [
            ("R001","Karen",20),("R002","Leo",25),("R003","Mia",30),
            ("R004","Noah",35),("R005","Olivia",40)
        ]
    },

    # ── 4. Very short KPT (fast food) ────────────────────────────────────────
    {
        "scenario_id": "S04", "label": "Very short KPT (5 min)",
        "kpt": 5,
        "riders": [
            ("R001","Paul",2),("R002","Quinn",5),("R003","Rita",7),
            ("R004","Sam",9),("R005","Tina",15)
        ]
    },

    # ── 5. Very long KPT (complex order) ─────────────────────────────────────
    {
        "scenario_id": "S05", "label": "Very long KPT (45 min)",
        "kpt": 45,
        "riders": [
            ("R001","Uma",10),("R002","Victor",25),("R003","Wendy",40),
            ("R004","Xander",47),("R005","Yara",55)
        ]
    },

    # ── 6. Tie-breaking (two riders equally optimal) ──────────────────────────
    {
        "scenario_id": "S06", "label": "Tie – two riders equidistant from ERT",
        "kpt": 15,
        "riders": [
            ("R001","Zoe",15),("R002","Aaron",19),("R003","Beth",10),
            ("R004","Carl",22),("R005","Dee",8)
        ]
    },

    # ── 7. Exactly one valid rider ────────────────────────────────────────────
    {
        "scenario_id": "S07", "label": "Only one valid rider",
        "kpt": 12,
        "riders": [
            ("R001","Eli",1),("R002","Fay",2),("R003","Gil",3),
            ("R004","Hana",14),("R005","Ivan",25)
        ]
    },

    # ── 8. All riders arrive at exactly ERT ──────────────────────────────────
    {
        "scenario_id": "S08", "label": "All riders at exactly ERT",
        "kpt": 10,
        "riders": [
            ("R001","Jade",12),("R002","Kyle",12),("R003","Luna",12),
            ("R004","Max",12),("R005","Nora",12)
        ]
    },

    # ── 9. Mixed fractional TTRs (real-world GPS estimates) ───────────────────
    {
        "scenario_id": "S09", "label": "Fractional TTRs – GPS precision",
        "kpt": 18,
        "riders": [
            ("R001","Omar",4.3),("R002","Pia",9.7),("R003","Raj",14.2),
            ("R004","Sue",19.5),("R005","Tom",22.1)
        ]
    },

    # ── 10. KPT=0 edge case ───────────────────────────────────────────────────
    {
        "scenario_id": "S10", "label": "Edge – KPT is 0 (order already ready)",
        "kpt": 0,
        "riders": [
            ("R001","Uma",0),("R002","Val",1),("R003","Will",2),
            ("R004","Xia",3),("R005","Yuki",5)
        ]
    },

    # ── 11. Single rider only ─────────────────────────────────────────────────
    {
        "scenario_id": "S11", "label": "Only one rider available",
        "kpt": 15,
        "riders": [("R001","Zack",16)]
    },

    # ── 12. Large fleet (10 riders) ───────────────────────────────────────────
    {
        "scenario_id": "S12", "label": "Large fleet – 10 riders",
        "kpt": 20,
        "riders": [
            ("R001","A",2),("R002","B",6),("R003","C",10),("R004","D",14),
            ("R005","E",18),("R006","F",20),("R007","G",22),("R008","H",24),
            ("R009","I",26),("R010","J",30)
        ]
    },

    # ── 13. Borderline late (within tolerance) ────────────────────────────────
    {
        "scenario_id": "S13", "label": "Rider at exact late-tolerance boundary",
        "kpt": 15,
        "riders": [
            ("R001","Alpha",10),("R002","Beta",20),  # 20 = ERT+3, exactly at limit
            ("R003","Gamma",21),                      # 21 = ERT+4, just outside limit
            ("R004","Delta",25),("R005","Epsilon",30)
        ]
    },

    # ── 14. Random stress test ────────────────────────────────────────────────
    {
        "scenario_id": "S14", "label": "Random stress – 5 riders, random TTRs",
        "kpt": random.randint(8, 30),
        "riders": [
            (f"R{i:03d}", f"Rider_{i}", round(random.uniform(1, 35), 1))
            for i in range(1, 6)
        ]
    },

    # ── 15. High KPT, all valid ───────────────────────────────────────────────
    {
        "scenario_id": "S15", "label": "High KPT – all riders delayed",
        "kpt": 30,
        "riders": [
            ("R001","P1",5),("R002","P2",10),("R003","P3",20),
            ("R004","P4",30),("R005","P5",32)
        ]
    },
]


# ── Run all scenarios & collect results ──────────────────────────────────────

def run_scenario(sc):
    kpt      = sc["kpt"]
    ert      = kpt + BUFFER
    riders   = [Rider(rid, name, ttr) for rid, name, ttr in sc["riders"]]
    optimal  = select_optimal_rider(riders, kpt)

    # Build per-rider rows
    rows = []
    for r in riders:
        rows.append({
            "scenario_id":   sc["scenario_id"],
            "label":         sc["label"],
            "kpt":           kpt,
            "buffer":        BUFFER,
            "ert":           ert,
            "rider_id":      r.rider_id,
            "rider_name":    r.name,
            "ttr":           r.ttr,
            "arrival_delta": round(r.arrival_delta, 2),
            "notify_delay":  round(r.notify_delay, 2),
            "is_valid":      "Yes" if r.ttr <= ert + LATE_TOLERANCE else "No",
            "selected":      "✓ SELECTED" if (optimal and r.rider_id == optimal.rider_id) else "",
        })
    return rows, optimal


def main():
    random.seed(42)

    all_rows    = []
    summary     = []

    print("\n" + "="*70)
    print("  DISPATCH COORDINATOR — TEST DATASET RUNNER")
    print("="*70)

    for sc in SCENARIO_GROUPS:
        rows, optimal = run_scenario(sc)
        all_rows.extend(rows)

        ert = sc["kpt"] + BUFFER
        result_str = (
            f"{optimal.name} (TTR={optimal.ttr}, delay={optimal.notify_delay:.1f}m)"
            if optimal else "⚠ NO VALID RIDER"
        )

        summary.append({
            "scenario_id":    sc["scenario_id"],
            "label":          sc["label"],
            "kpt":            sc["kpt"],
            "ert":            ert,
            "num_riders":     len(sc["riders"]),
            "selected_rider": optimal.name if optimal else "None",
            "selected_ttr":   optimal.ttr  if optimal else "—",
            "notify_delay":   f"{optimal.notify_delay:.1f}" if optimal else "—",
            "outcome":        "Delayed" if (optimal and optimal.notify_delay > 0)
                              else ("Immediate" if optimal else "No Rider"),
        })

        print(f"\n[{sc['scenario_id']}] {sc['label']}")
        print(f"  KPT={sc['kpt']}m | ERT={ert}m | Riders={len(sc['riders'])}")
        print(f"  ┌{'─'*54}┐")
        print(f"  │ {'Rider':<10} {'TTR':>5}  {'Δ Arrival':>10}  {'Delay':>7}  {'Valid':>5}  {'':>10}│")
        print(f"  ├{'─'*54}┤")
        for r in rows:
            flag = "✓" if r["selected"] else " "
            print(f"  │{flag} {r['rider_name']:<10} {r['ttr']:>5}m {r['arrival_delta']:>+10.1f}m "
                  f"{r['notify_delay']:>6.1f}m  {r['is_valid']:>5}  {r['selected']:<10}│")
        print(f"  └{'─'*54}┘")
        print(f"  → Result: {result_str}")

    # ── Write CSVs ────────────────────────────────────────────────────────────

    detail_path  = "/mnt/user-data/outputs/dispatch_test_dataset.csv"
    summary_path = "/mnt/user-data/outputs/dispatch_test_summary.csv"

    detail_fields = ["scenario_id","label","kpt","buffer","ert",
                     "rider_id","rider_name","ttr","arrival_delta",
                     "notify_delay","is_valid","selected"]
    with open(detail_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=detail_fields)
        w.writeheader(); w.writerows(all_rows)

    summary_fields = ["scenario_id","label","kpt","ert","num_riders",
                      "selected_rider","selected_ttr","notify_delay","outcome"]
    with open(summary_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=summary_fields)
        w.writeheader(); w.writerows(summary)

    print("\n" + "="*70)
    print(f"  ✅  Detail CSV  → {detail_path}")
    print(f"  ✅  Summary CSV → {summary_path}")
    print(f"  Total scenarios : {len(SCENARIO_GROUPS)}")
    print(f"  Total rider rows: {len(all_rows)}")

    outcomes = [s["outcome"] for s in summary]
    print(f"  Immediate assignments : {outcomes.count('Immediate')}")
    print(f"  Delayed  assignments  : {outcomes.count('Delayed')}")
    print(f"  No valid rider        : {outcomes.count('No Rider')}")
    print("="*70 + "\n")


if __name__ == "__main__":
    main()
