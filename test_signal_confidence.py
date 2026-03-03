"""
test_signal_confidence.py
─────────────────────────
Runs every scenario in training_dataset.py against the
MerchantSignalTracker / calculate_signal_confidence_score implementation
and prints a detailed, human-readable verification report.

Run with:
    python test_signal_confidence.py
"""

import math
from collections import deque
from datetime import datetime, timedelta
from typing import Optional

# ── paste / import the implementation ────────────────────────────────────────

def calculate_signal_confidence_score(
    merchant_marked_ready: datetime,
    rider_arrival: datetime,
    rider_pickup: datetime,
    history: deque,
    max_history: int = 20,
    delay_threshold_seconds: int = 300,
    decay_factor: float = 0.85,
) -> float:
    effective_ready = max(merchant_marked_ready, rider_arrival)
    wait_seconds = (rider_pickup - effective_ready).total_seconds()

    if wait_seconds <= 0:
        order_score = 1.0
    elif wait_seconds <= delay_threshold_seconds:
        order_score = 1.0 - 0.5 * (wait_seconds / delay_threshold_seconds)
    else:
        excess = wait_seconds - delay_threshold_seconds
        order_score = 0.5 * math.exp(-excess / delay_threshold_seconds)

    order_score = max(0.0, min(1.0, order_score))
    history.append(order_score)
    if len(history) > max_history:
        history.popleft()

    weighted_sum, weight_total = 0.0, 0.0
    for i, score in enumerate(reversed(history)):
        weight = decay_factor ** i
        weighted_sum += weight * score
        weight_total += weight

    confidence_score = weighted_sum / weight_total if weight_total > 0 else 0.0
    return round(max(0.0, min(1.0, confidence_score)), 4)


class MerchantSignalTracker:
    def __init__(self, max_history=20, delay_threshold_seconds=300, decay_factor=0.85):
        self.max_history = max_history
        self.delay_threshold_seconds = delay_threshold_seconds
        self.decay_factor = decay_factor
        self._histories: dict[str, deque] = {}

    def record_order(self, merchant_id, merchant_marked_ready, rider_arrival, rider_pickup):
        if merchant_id not in self._histories:
            self._histories[merchant_id] = deque()
        return calculate_signal_confidence_score(
            merchant_marked_ready, rider_arrival, rider_pickup,
            self._histories[merchant_id],
            self.max_history, self.delay_threshold_seconds, self.decay_factor,
        )

    def get_score(self, merchant_id) -> Optional[float]:
        h = self._histories.get(merchant_id)
        if not h:
            return None
        ws, wt = 0.0, 0.0
        for i, s in enumerate(reversed(h)):
            w = self.decay_factor ** i
            ws += w * s
            wt += w
        return round(ws / wt, 4)

    def reset_merchant(self, merchant_id):
        self._histories.pop(merchant_id, None)


# ── import dataset ────────────────────────────────────────────────────────────

from training_dataset import SCENARIOS

# ── formatting helpers ────────────────────────────────────────────────────────

PASS = "✅ PASS"
FAIL = "❌ FAIL"
BAR_WIDTH = 40

TREND_EMOJI = {"high": "📈", "mid": "〰️ ", "low": "📉"}


def score_bar(score: float, width: int = BAR_WIDTH) -> str:
    filled = round(score * width)
    return "[" + "█" * filled + "░" * (width - filled) + f"] {score:.4f}"


def wait_label(seconds: float) -> str:
    if seconds <= 0:
        return "instant (≤0 s)"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s ({seconds:.0f} s)"


def order_score_from_wait(wait_s: float, threshold: int = 300) -> float:
    if wait_s <= 0:
        return 1.0
    elif wait_s <= threshold:
        return 1.0 - 0.5 * (wait_s / threshold)
    else:
        excess = wait_s - threshold
        return max(0.0, 0.5 * math.exp(-excess / threshold))


# ── main test runner ──────────────────────────────────────────────────────────

def run_tests() -> None:
    tracker = MerchantSignalTracker()
    total = len(SCENARIOS)
    passed = 0

    print("=" * 72)
    print("  MERCHANT SIGNAL CONFIDENCE SCORE — TRAINING DATASET VERIFICATION")
    print("=" * 72)

    for idx, scenario in enumerate(SCENARIOS, start=1):
        merchant_id = f"merchant_{idx:02d}"
        name        = scenario["name"]
        description = scenario["description"]
        orders      = scenario["orders"]
        lo, hi      = scenario["expected_score_range"]
        trend       = scenario["expected_trend"]

        print(f"\n{'─' * 72}")
        print(f"  SCENARIO {idx}/{total}: {name}")
        print(f"{'─' * 72}")
        print(f"  Description : {description}")
        print(f"  Orders      : {len(orders)}")
        print(f"  Trend       : {TREND_EMOJI[trend]} {trend.upper()}")
        print(f"  Expected    : [{lo:.2f} – {hi:.2f}]")
        print()

        # ── per-order detail table ────────────────────────────────────────
        print(f"  {'#':>3}  {'Ready→Arrival→Pickup (offset min)':^38}  "
              f"{'Wait':^14}  {'Order Score':^11}  {'Rolling Score':^13}")
        print(f"  {'─'*3}  {'─'*38}  {'─'*14}  {'─'*11}  {'─'*13}")

        rolling_score = None
        order_scores  = []

        BASE = orders[0][0].replace(hour=12, minute=0, second=0, microsecond=0)
        # Use first order's merchant_marked_ready as reference zero

        ref = orders[0][0]

        for i, (mmr, ra, rp) in enumerate(orders, start=1):
            rolling_score = tracker.record_order(merchant_id, mmr, ra, rp)

            effective_ready = max(mmr, ra)
            wait_s = (rp - effective_ready).total_seconds()
            oscore = order_score_from_wait(wait_s)
            order_scores.append(oscore)

            # offset from ref in minutes for readability
            mmr_off = (mmr - ref).total_seconds() / 60
            ra_off  = (ra  - ref).total_seconds() / 60
            rp_off  = (rp  - ref).total_seconds() / 60

            offsets = f"t+{mmr_off:4.0f} / t+{ra_off:4.0f} / t+{rp_off:4.0f}"
            print(f"  {i:>3}  {offsets:^38}  {wait_label(wait_s):^14}  "
                  f"{oscore:^11.4f}  {rolling_score:^13.4f}")

        # ── final score bar ───────────────────────────────────────────────
        print()
        print(f"  Final Score : {score_bar(rolling_score)}")

        # ── assertion ─────────────────────────────────────────────────────
        in_range = lo <= rolling_score <= hi
        status   = PASS if in_range else FAIL
        if in_range:
            passed += 1

        print(f"  Assertion   : {status}  "
              f"(score={rolling_score:.4f}, expected=[{lo:.2f}, {hi:.2f}])")

        if not in_range:
            if rolling_score < lo:
                print(f"  ⚠️  Score is {lo - rolling_score:.4f} below the lower bound!")
            else:
                print(f"  ⚠️  Score is {rolling_score - hi:.4f} above the upper bound!")

    # ── summary ───────────────────────────────────────────────────────────────
    print(f"\n{'=' * 72}")
    print(f"  SUMMARY: {passed}/{total} scenarios PASSED")
    if passed == total:
        print("  🎉 All scenarios passed! Implementation matches expected behaviour.")
    else:
        failed = total - passed
        print(f"  ⚠️  {failed} scenario(s) FAILED. Review the output above.")
    print("=" * 72)

    # ── score distribution analysis ───────────────────────────────────────────
    print("\n  SCORE DISTRIBUTION BY TREND CATEGORY")
    print(f"  {'─' * 50}")
    all_final: dict[str, list] = {"high": [], "mid": [], "low": []}

    tmp_tracker = MerchantSignalTracker()
    for idx, scenario in enumerate(SCENARIOS, start=1):
        mid = f"check_{idx}"
        for mmr, ra, rp in scenario["orders"]:
            s = tmp_tracker.record_order(mid, mmr, ra, rp)
        all_final[scenario["expected_trend"]].append(s)

    for trend, scores in all_final.items():
        avg = sum(scores) / len(scores) if scores else 0
        print(f"  {TREND_EMOJI[trend]} {trend.upper():4s} → "
              f"final scores: {[f'{s:.4f}' for s in scores]}  "
              f"(avg={avg:.4f})")

    print()


if __name__ == "__main__":
    run_tests()
