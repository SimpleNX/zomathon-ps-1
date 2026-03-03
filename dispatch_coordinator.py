"""
Dispatch Coordinator — Optimal Rider Selection with Delayed Assignment
======================================================================
Given:
  - KPT  : Kitchen Prep Time (minutes)  — how long until food is ready
  - TTR  : Time to Restaurant (minutes)  — how long each rider needs to arrive
  - BUFFER: Safety buffer (minutes)      — extra cushion before food is ready

Logic:
  effective_ready_time = KPT + BUFFER          # food is "safe to collect" at this point
  ideal_notify_time    = effective_ready_time - TTR   # notify rider this many minutes from now
    > 0  → delayed assignment  (notify rider later so they arrive right on time)
    = 0  → notify immediately, rider arrives exactly on time
    < 0  → rider is already "too slow"; pick the closest one above threshold

Optimal rider = the one whose |arrival_time - effective_ready_time| is minimised,
                preferring slight early over late, and never choosing a rider that
                would arrive more than LATE_TOLERANCE minutes after food is ready.
"""

import time
import threading
from dataclasses import dataclass, field
from typing import List, Optional

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
KPT           = 15   # minutes – Kitchen Prep Time
BUFFER        = 2    # minutes – safety buffer
LATE_TOLERANCE = 3   # minutes – max acceptable lateness after food is ready

EFFECTIVE_READY = KPT + BUFFER   # 17 minutes from now


# ──────────────────────────────────────────────
# Data model
# ──────────────────────────────────────────────
@dataclass
class Rider:
    rider_id: str
    name: str
    ttr: float          # Time to Restaurant in minutes

    # Computed fields (filled by dispatcher)
    arrival_delta: float = field(init=False, default=0.0)   # arrival vs effective_ready
    notify_delay: float  = field(init=False, default=0.0)   # minutes from now to notify


# ──────────────────────────────────────────────
# Core dispatcher
# ──────────────────────────────────────────────
def compute_assignment(rider: Rider) -> None:
    """
    Compute how many minutes to *delay* the notification so the rider
    arrives exactly at EFFECTIVE_READY time.
    """
    # positive  → rider arrives before food is ready (delay notification)
    # negative  → rider arrives after food is ready  (too slow)
    rider.arrival_delta = EFFECTIVE_READY - rider.ttr
    rider.notify_delay  = max(0.0, rider.arrival_delta)   # can't notify in the past


def select_optimal_rider(riders: List[Rider]) -> Optional[Rider]:
    """
    Select the best rider:
      1. Discard riders whose TTR > EFFECTIVE_READY + LATE_TOLERANCE (too slow).
      2. Among the rest, prefer the one with the *smallest positive* arrival_delta
         (arrives just in time or slightly early).
    """
    for r in riders:
        compute_assignment(r)

    # Filter out unacceptably late riders
    candidates = [r for r in riders if r.ttr <= EFFECTIVE_READY + LATE_TOLERANCE]

    if not candidates:
        return None  # no suitable rider found

    # Sort: minimise |arrival_delta|, with a slight preference for early over late
    candidates.sort(key=lambda r: (abs(r.arrival_delta), -r.arrival_delta))
    return candidates[0]


# ──────────────────────────────────────────────
# Notification mechanism (simulated)
# ──────────────────────────────────────────────
def notify_rider(rider: Rider) -> None:
    """Simulate sending a push notification to the rider."""
    print(f"\n🔔  [NOTIFICATION SENT] → Rider {rider.name} ({rider.rider_id})")
    print(f"    Please head to the restaurant now.")
    print(f"    Expected arrival in {rider.ttr:.1f} min | Food ready in {EFFECTIVE_READY:.1f} min (incl. {BUFFER}-min buffer)")


def schedule_notification(rider: Rider, delay_minutes: float) -> None:
    """
    Schedule a notification to be sent after `delay_minutes`.
    Uses a background thread so the main program isn't blocked.
    (In production this would be a job-queue entry, e.g. Celery / Redis.)
    """
    delay_seconds = delay_minutes * 60   # convert for real use; kept short for demo

    if delay_minutes > 0:
        print(f"\n⏳  Delayed assignment for Rider {rider.name}:")
        print(f"    Notification will be sent in {delay_minutes:.1f} minute(s).")
        print(f"    (Simulation: sleeping {delay_seconds:.0f} s … set to 3 s for demo)")
        delay_seconds = 3   # ← shortened to 3 seconds for demonstration only
    else:
        print(f"\n✅  Immediate assignment for Rider {rider.name}.")

    def _send():
        time.sleep(delay_seconds)
        notify_rider(rider)

    t = threading.Thread(target=_send, daemon=True)
    t.start()
    return t


# ──────────────────────────────────────────────
# Main demo
# ──────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  DISPATCH COORDINATOR — Rider Selection Engine")
    print("=" * 60)
    print(f"\n  Kitchen Prep Time (KPT) : {KPT} min")
    print(f"  Safety Buffer           : {BUFFER} min")
    print(f"  Effective Ready Time    : {EFFECTIVE_READY} min from now")
    print(f"  Late Tolerance          : {LATE_TOLERANCE} min\n")

    # 5 nearby riders with varying TTRs
    riders = [
        Rider("R001", "Alice",   ttr=5.0),   # very fast → big delay needed
        Rider("R002", "Bob",     ttr=10.0),  # faster than ready time → moderate delay
        Rider("R003", "Charlie", ttr=15.0),  # arrives at KPT (before buffer consumed)
        Rider("R004", "Diana",   ttr=17.0),  # arrives exactly at effective_ready ✓ ideal
        Rider("R005", "Eve",     ttr=22.0),  # too slow → exceeds tolerance
    ]

    print("-" * 60)
    print(f"  {'Rider':<10} {'TTR':>6}  {'Notify Delay':>14}  {'Arrival Delta':>15}  Status")
    print("-" * 60)

    for r in riders:
        compute_assignment(r)
        lateness = -r.arrival_delta   # positive means arrives late
        if r.ttr > EFFECTIVE_READY + LATE_TOLERANCE:
            status = "❌ Too slow"
        elif r.notify_delay > 0:
            status = f"⏳ Delayed by {r.notify_delay:.1f} min"
        else:
            status = "✅ Immediate"
        print(f"  {r.name:<10} {r.ttr:>5.1f}m  {r.notify_delay:>13.1f}m  {r.arrival_delta:>+14.1f}m  {status}")

    print("-" * 60)

    optimal = select_optimal_rider(riders)

    if optimal is None:
        print("\n⚠️  No suitable rider found! All riders are too slow.")
        return

    print(f"\n🏆  OPTIMAL RIDER SELECTED: {optimal.name} (ID: {optimal.rider_id})")
    print(f"    TTR          : {optimal.ttr} min")
    print(f"    Notify Delay : {optimal.notify_delay:.1f} min")
    print(f"    Arrival Delta: {optimal.arrival_delta:+.1f} min vs food-ready time")

    # Schedule (or immediately send) the notification
    thread = schedule_notification(optimal, optimal.notify_delay)
    thread.join()   # wait so demo output is complete

    print("\n  Dispatch complete.\n")


if __name__ == "__main__":
    main()
