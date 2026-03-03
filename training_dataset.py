"""
Training dataset for MerchantSignalTracker / calculate_signal_confidence_score.

Each scenario is a list of orders for a single merchant, annotated with:
  - a human-readable description
  - the three timestamps (merchant_marked_ready, rider_arrival, rider_pickup)
  - expected_trend: "high" | "mid" | "low" (broad band for the final score)
  - expected_score_range: (min, max) tight numeric assertion

All times are expressed as offsets from a fixed epoch so they are easy to read.
"""

from datetime import datetime, timedelta

# ── helpers ──────────────────────────────────────────────────────────────────

BASE = datetime(2024, 1, 1, 12, 0, 0)   # noon on a fixed reference day


def t(minutes: float) -> datetime:
    """Return a datetime that is `minutes` after BASE."""
    return BASE + timedelta(minutes=minutes)


# ── dataset definition ───────────────────────────────────────────────────────

SCENARIOS = [

    # ══════════════════════════════════════════════════════════════════════════
    # 1. PERFECT MERCHANT — always ready before rider, zero excess wait
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Perfect merchant — consistently instant pickup",
        "description": (
            "Merchant marks ready 2 min before rider arrives every time. "
            "Rider picks up immediately on arrival. "
            "Score should converge near 1.0."
        ),
        "expected_trend": "high",
        "expected_score_range": (0.92, 1.0),
        "orders": [
            # (merchant_marked_ready, rider_arrival, rider_pickup)
            # Rider arrival is the later time → wait = pickup − arrival ≈ 0
            (t(0),   t(2),   t(2)),    # order 1
            (t(10),  t(12),  t(12)),   # order 2
            (t(20),  t(22),  t(22)),   # order 3
            (t(30),  t(32),  t(32)),   # order 4
            (t(40),  t(42),  t(42)),   # order 5
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 2. PERFECTLY BAD MERCHANT — always has 10-min excess wait
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Consistently terrible merchant — 10-min excess wait every order",
        "description": (
            "Merchant marks ready, rider arrives, but food never actually ready. "
            "Rider waits 10 minutes past threshold every single order. "
            "Score should converge near 0.0."
        ),
        "expected_trend": "low",
        "expected_score_range": (0.0, 0.22),
        "orders": [
            # excess wait = pickup − max(ready, arrival) = 10 min = 600 s
            (t(0),  t(1),  t(11)),   # order 1: wait = 10 min
            (t(20), t(21), t(31)),   # order 2
            (t(40), t(41), t(51)),   # order 3
            (t(60), t(61), t(71)),   # order 4
            (t(80), t(81), t(91)),   # order 5
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 3. AVERAGE MERCHANT — mix of good and mildly delayed orders
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Average merchant — mix of on-time and 3-min delay orders",
        "description": (
            "Half of orders are instant pickups; the other half have a 3-min "
            "delay (within the 5-min threshold). Score should land mid-range."
        ),
        "expected_trend": "mid",
        "expected_score_range": (0.60, 0.85),
        "orders": [
            (t(0),  t(2),  t(2)),    # perfect
            (t(10), t(12), t(15)),   # 3-min delay
            (t(20), t(22), t(22)),   # perfect
            (t(30), t(32), t(35)),   # 3-min delay
            (t(40), t(42), t(42)),   # perfect
            (t(50), t(52), t(55)),   # 3-min delay
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 4. RECOVERING MERCHANT — started bad, now good (recent bias test)
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Recovering merchant — bad history, now consistently perfect",
        "description": (
            "First 5 orders had a 10-min delay each. Last 5 orders are instant. "
            "Due to recency weighting the final score should be noticeably higher "
            "than 0.5 — the recent run of good orders should dominate."
        ),
        "expected_trend": "mid",
        "expected_score_range": (0.55, 0.85),
        "orders": [
            # bad streak
            (t(0),   t(1),   t(11)),
            (t(20),  t(21),  t(31)),
            (t(40),  t(41),  t(51)),
            (t(60),  t(61),  t(71)),
            (t(80),  t(81),  t(91)),
            # recovery streak
            (t(100), t(102), t(102)),
            (t(110), t(112), t(112)),
            (t(120), t(122), t(122)),
            (t(130), t(132), t(132)),
            (t(140), t(142), t(142)),
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 5. DEGRADING MERCHANT — started great, now terrible (recency bias test)
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Degrading merchant — once great, now consistently bad",
        "description": (
            "First 5 orders were instant. Last 5 have a 10-min excess wait. "
            "Score should have dropped well below 0.5 by the end thanks to "
            "recency weighting penalising the recent failures heavily."
        ),
        "expected_trend": "low",
        "expected_score_range": (0.10, 0.45),
        "orders": [
            # golden era
            (t(0),   t(2),   t(2)),
            (t(10),  t(12),  t(12)),
            (t(20),  t(22),  t(22)),
            (t(30),  t(32),  t(32)),
            (t(40),  t(42),  t(42)),
            # decline
            (t(50),  t(51),  t(61)),
            (t(60),  t(61),  t(71)),
            (t(70),  t(71),  t(81)),
            (t(80),  t(81),  t(91)),
            (t(90),  t(91),  t(101)),
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 6. EDGE CASE — rider arrives before merchant marks ready
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Rider arrives early — merchant not ready yet",
        "description": (
            "Rider arrives 3 min before merchant marks ready. "
            "effective_ready = merchant_marked_ready. "
            "Pickup is 1 min after effective_ready — no penalty."
        ),
        "expected_trend": "high",
        "expected_score_range": (0.88, 1.0),
        "orders": [
            # rider_arrival=5, merchant_marked_ready=8, pickup=9 → wait=1 min
            (t(8), t(5), t(9)),
            (t(18), t(15), t(19)),
            (t(28), t(25), t(29)),
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 7. EDGE CASE — pickup exactly at threshold (exactly 5 min)
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Exact threshold — pickup exactly 5 min after effective ready",
        "description": (
            "Wait = 300 s exactly → order_score = 0.5. "
            "With multiple such orders the WMA should settle at 0.5."
        ),
        "expected_trend": "mid",
        "expected_score_range": (0.48, 0.52),
        "orders": [
            (t(0),  t(1),  t(6)),    # wait = 5 min
            (t(10), t(11), t(16)),
            (t(20), t(21), t(26)),
            (t(30), t(31), t(36)),
            (t(40), t(41), t(46)),
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 8. SINGLE ORDER — cold start behaviour
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Single perfect order — cold start",
        "description": (
            "Only one order in history. Score should equal the raw order score "
            "for an instant pickup → 1.0."
        ),
        "expected_trend": "high",
        "expected_score_range": (0.99, 1.0),
        "orders": [
            (t(0), t(2), t(2)),
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 9. VERY LONG DELAY — 30-minute wait after threshold
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Extreme delay — 30-min excess wait each order",
        "description": (
            "Food is ready, rider arrives, but pickup is 30 min late every time. "
            "Exponential penalty should push score toward ~0."
        ),
        "expected_trend": "low",
        "expected_score_range": (0.0, 0.08),
        "orders": [
            (t(0),  t(1),  t(36)),   # excess = 35 min
            (t(50), t(51), t(86)),
            (t(100), t(101), t(136)),
        ],
    },

    # ══════════════════════════════════════════════════════════════════════════
    # 10. NOISY MERCHANT — alternating perfect and bad orders
    # ══════════════════════════════════════════════════════════════════════════
    {
        "name": "Noisy merchant — alternating perfect and 8-min-delay orders",
        "description": (
            "Zigzag pattern: perfect, bad, perfect, bad … "
            "WMA should stabilise in the mid range, leaning slightly toward the "
            "most-recent order due to recency weighting."
        ),
        "expected_trend": "mid",
        "expected_score_range": (0.30, 0.70),
        "orders": [
            (t(0),  t(2),  t(2)),    # perfect
            (t(10), t(11), t(24)),   # 13-min wait → big penalty
            (t(30), t(32), t(32)),   # perfect
            (t(40), t(41), t(54)),   # 13-min wait
            (t(60), t(62), t(62)),   # perfect
            (t(70), t(71), t(84)),   # 13-min wait
            (t(90), t(92), t(92)),   # perfect  ← most recent
        ],
    },
]
