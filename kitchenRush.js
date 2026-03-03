/**
 * Kitchen Rush Detection Service
 *
 * Tracks rider dwell time (pickup - arrival) at restaurants.
 * Flags a restaurant as "In Rush" if avg dwell of last 5 riders
 * exceeds historical baseline by 30%. Resets after 2 consecutive
 * normal orders.
 *
 * Redis Keys:
 *   rush:dwell:{restaurantId}        → List (last 5 dwell times, seconds)
 *   rush:baseline:{restaurantId}     → String (historical avg baseline, seconds)
 *   rush:status:{restaurantId}       → Hash { inRush, normalStreak }
 */

const redis = require('redis');

const WINDOW_SIZE       = 5;     // rolling window of last N orders
const RUSH_THRESHOLD    = 1.30;  // 30% above baseline triggers rush
const RESET_STREAK      = 2;     // consecutive normal orders needed to reset
const RUSH_MULTIPLIER   = 1.25;

class KitchenRushService {
  constructor(redisConfig = {}) {
    this.client = redis.createClient(redisConfig);
    this.client.on('error', (err) => console.error('[Redis Error]', err));
  }

  async connect() {
    await this.client.connect();
    console.log('[KitchenRushService] Connected to Redis');
  }

  async disconnect() {
    await this.client.quit();
  }

  // ─── Key helpers ──────────────────────────────────────────────────────────

  _dwellKey(restaurantId)    { return `rush:dwell:${restaurantId}`; }
  _baselineKey(restaurantId) { return `rush:baseline:${restaurantId}`; }
  _statusKey(restaurantId)   { return `rush:status:${restaurantId}`; }

  // ─── Baseline management ──────────────────────────────────────────────────

  /**
   * Set (or update) the historical baseline for a restaurant.
   * @param {string} restaurantId
   * @param {number} baselineSeconds  Average historical dwell time in seconds
   */
  async setBaseline(restaurantId, baselineSeconds) {
    await this.client.set(this._baselineKey(restaurantId), baselineSeconds);
  }

  async getBaseline(restaurantId) {
    const val = await this.client.get(this._baselineKey(restaurantId));
    return val !== null ? parseFloat(val) : null;
  }

  // ─── Core logic ───────────────────────────────────────────────────────────

  /**
   * Record a rider's dwell event and evaluate rush status.
   *
   * @param {string} restaurantId
   * @param {object} event
   * @param {number} event.arrivalTime   Unix timestamp (seconds or ms)
   * @param {number} event.pickupTime    Unix timestamp (seconds or ms)
   * @returns {object} { restaurantId, inRush, multiplier, avgDwellTime,
   *                     baseline, windowSize, normalStreak }
   */
  async recordDwell(restaurantId, { arrivalTime, pickupTime }) {
    // Normalise to seconds if timestamps look like milliseconds
    if (arrivalTime > 1e10) arrivalTime /= 1000;
    if (pickupTime  > 1e10) pickupTime  /= 1000;

    const dwellTime = pickupTime - arrivalTime;
    if (dwellTime < 0) throw new Error('pickupTime must be >= arrivalTime');

    const dwellKey   = this._dwellKey(restaurantId);
    const statusKey  = this._statusKey(restaurantId);

    // Push new dwell, trim to window size (keep most recent WINDOW_SIZE items)
    await this.client.rPush(dwellKey, dwellTime.toString());
    await this.client.lTrim(dwellKey, -WINDOW_SIZE, -1);

    // Fetch current window
    const rawList = await this.client.lRange(dwellKey, 0, -1);
    const dwellList = rawList.map(Number);
    const avgDwell = dwellList.reduce((s, v) => s + v, 0) / dwellList.length;

    // Fetch baseline (default: first order sets baseline implicitly)
    let baseline = await this.getBaseline(restaurantId);
    if (baseline === null) {
      // Bootstrap baseline from current window if not set
      baseline = avgDwell;
      await this.setBaseline(restaurantId, baseline);
    }

    // Current status
    const rawStatus = await this.client.hGetAll(statusKey);
    let inRush      = rawStatus.inRush      === 'true';
    let normalStreak = parseInt(rawStatus.normalStreak || '0', 10);

    const isOverThreshold = avgDwell > baseline * RUSH_THRESHOLD;

    if (isOverThreshold) {
      // Enter or remain in rush; reset normal streak
      inRush       = true;
      normalStreak = 0;
    } else {
      if (inRush) {
        // Accumulate consecutive normal orders
        normalStreak += 1;
        if (normalStreak >= RESET_STREAK) {
          inRush       = false;
          normalStreak = 0;
          // Update baseline with the calmer window average
          await this.setBaseline(restaurantId, avgDwell);
          baseline = avgDwell;
        }
      }
      // If not in rush, nothing to reset
    }

    // Persist status
    await this.client.hSet(statusKey, {
      inRush:       inRush.toString(),
      normalStreak: normalStreak.toString(),
    });

    const multiplier = inRush ? RUSH_MULTIPLIER : 1.0;

    return {
      restaurantId,
      inRush,
      multiplier,
      avgDwellTime:  parseFloat(avgDwell.toFixed(2)),
      baseline:      parseFloat(baseline.toFixed(2)),
      windowSize:    dwellList.length,
      normalStreak,
      dwellTime:     parseFloat(dwellTime.toFixed(2)),
    };
  }

  /**
   * Get current rush status without recording a new event.
   */
  async getStatus(restaurantId) {
    const statusKey = this._statusKey(restaurantId);
    const dwellKey  = this._dwellKey(restaurantId);

    const [rawStatus, rawList, baseline] = await Promise.all([
      this.client.hGetAll(statusKey),
      this.client.lRange(dwellKey, 0, -1),
      this.getBaseline(restaurantId),
    ]);

    const inRush      = rawStatus.inRush === 'true';
    const normalStreak = parseInt(rawStatus.normalStreak || '0', 10);
    const dwellList   = rawList.map(Number);
    const avgDwell    = dwellList.length
      ? dwellList.reduce((s, v) => s + v, 0) / dwellList.length
      : null;

    return {
      restaurantId,
      inRush,
      multiplier:   inRush ? RUSH_MULTIPLIER : 1.0,
      avgDwellTime: avgDwell !== null ? parseFloat(avgDwell.toFixed(2)) : null,
      baseline,
      windowSize:   dwellList.length,
      normalStreak,
    };
  }

  /**
   * Reset all rush state for a restaurant (useful for testing / admin).
   */
  async reset(restaurantId) {
    await Promise.all([
      this.client.del(this._dwellKey(restaurantId)),
      this.client.del(this._statusKey(restaurantId)),
      this.client.del(this._baselineKey(restaurantId)),
    ]);
  }
}

module.exports = { KitchenRushService, RUSH_MULTIPLIER, RUSH_THRESHOLD, WINDOW_SIZE, RESET_STREAK };
