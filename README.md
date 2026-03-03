# Kitchen Rush Detection Service

Detects when a restaurant is experiencing a **Kitchen Rush** by tracking rider
dwell times (pickupTime − arrivalTime) in a Redis-backed rolling window.

---

## How it works

| Concept | Detail |
|---|---|
| **Dwell time** | `pickupTime − arrivalTime` per rider (seconds) |
| **Window** | Rolling last **5** orders per restaurant |
| **Rush trigger** | `avgDwell > baseline × 1.30` |
| **Rush multiplier** | **1.25×** returned while in rush |
| **Reset condition** | **2 consecutive** normal orders resets the flag |

### State machine

```
NORMAL ──[avg > baseline×1.3]──► IN RUSH
IN RUSH ──[1 normal order]──────► IN RUSH  (normalStreak=1)
IN RUSH ──[2 normal orders]─────► NORMAL   (baseline updated to calm avg)
IN RUSH ──[rush order mid-reset]► IN RUSH  (normalStreak reset to 0)
```

### Redis keys (per restaurantId)

| Key | Type | Purpose |
|---|---|---|
| `rush:dwell:{id}` | List | Last 5 dwell times (seconds) |
| `rush:baseline:{id}` | String | Historical avg baseline |
| `rush:status:{id}` | Hash | `{ inRush, normalStreak }` |

---

## Quick start

```bash
npm install
# Redis must be running (or set REDIS_URL)
npm start          # default port 3000
```

---

## HTTP API

### Record a rider dwell event
```
POST /dwell/:restaurantId
{ "arrivalTime": 1700000000, "pickupTime": 1700000420 }
```
Response:
```json
{
  "restaurantId": "rest-42",
  "inRush": true,
  "multiplier": 1.25,
  "avgDwellTime": 410.0,
  "baseline": 300.0,
  "windowSize": 5,
  "normalStreak": 0,
  "dwellTime": 420.0
}
```

### Query status (no side-effects)
```
GET /status/:restaurantId
```

### Set historical baseline (seconds)
```
POST /baseline/:restaurantId
{ "baseline": 300 }
```

### Hard reset
```
DELETE /reset/:restaurantId
```

---

## Configuration (kitchenRush.js)

| Constant | Default | Meaning |
|---|---|---|
| `WINDOW_SIZE` | 5 | Rolling order window |
| `RUSH_THRESHOLD` | 1.30 | % above baseline that triggers rush |
| `RESET_STREAK` | 2 | Consecutive normal orders to exit rush |
| `RUSH_MULTIPLIER` | 1.25 | Fee multiplier during rush |

---

## Tests

Tests use an inline Redis mock — no real Redis required.

```bash
npx jest
```

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `PORT` | 3000 | HTTP listen port |
| `REDIS_URL` | `redis://localhost:6379` | Redis connection string |
