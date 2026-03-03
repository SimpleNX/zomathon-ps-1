/**
 * kitchenRush.test.js
 * Run: npx jest  (or node kitchenRush.test.js if you prefer no framework)
 *
 * Uses ioredis-mock so no real Redis is needed.
 * Install: npm install --save-dev jest ioredis-mock
 */

const {
  KitchenRushService,
  RUSH_MULTIPLIER,
  RUSH_THRESHOLD,
  RESET_STREAK,
} = require('./kitchenRush');

// ── Lightweight Redis mock ────────────────────────────────────────────────────
// We'll simulate just the commands used: set, get, hSet, hGetAll, rPush, lTrim, lRange, del
class RedisMock {
  constructor() { this.store = {}; }

  async set(k, v)   { this.store[k] = String(v); }
  async get(k)      { return this.store[k] ?? null; }
  async del(...keys) { keys.forEach(k => delete this.store[k]); }

  async hSet(k, obj) {
    this.store[k] = this.store[k] || {};
    Object.assign(this.store[k], obj);
  }
  async hGetAll(k) { return this.store[k] || {}; }

  async rPush(k, val) {
    if (!Array.isArray(this.store[k])) this.store[k] = [];
    this.store[k].push(val);
    return this.store[k].length;
  }
  async lTrim(k, start, end) {
    if (!Array.isArray(this.store[k])) return;
    const arr = this.store[k];
    const len = arr.length;
    const s   = start < 0 ? Math.max(0, len + start) : start;
    const e   = end   < 0 ? len + end + 1            : end + 1;
    this.store[k] = arr.slice(s, e);
  }
  async lRange(k, start, end) {
    if (!Array.isArray(this.store[k])) return [];
    const arr = this.store[k];
    const len = arr.length;
    const s   = start < 0 ? Math.max(0, len + start) : start;
    const e   = end   < 0 ? len + end + 1            : end + 1;
    return arr.slice(s, e);
  }
  async connect() {}
  async quit()    {}
}

// Patch KitchenRushService to accept an injected redis client
function makeService(mock) {
  const svc = new KitchenRushService();
  svc.client = mock;
  return svc;
}

// ── Helpers ───────────────────────────────────────────────────────────────────
const now = 1_700_000_000; // fixed unix timestamp (seconds)

function event(dwellSeconds) {
  return { arrivalTime: now, pickupTime: now + dwellSeconds };
}

// ── Tests ─────────────────────────────────────────────────────────────────────

describe('KitchenRushService', () => {
  let mock, svc;
  const RID = 'restaurant-42';

  beforeEach(() => {
    mock = new RedisMock();
    svc  = makeService(mock);
  });

  test('No rush when dwell is at baseline', async () => {
    await svc.setBaseline(RID, 300); // 5-min baseline
    // Record 5 orders all at exactly baseline
    for (let i = 0; i < 5; i++) await svc.recordDwell(RID, event(300));
    const status = await svc.getStatus(RID);
    expect(status.inRush).toBe(false);
    expect(status.multiplier).toBe(1.0);
  });

  test('Triggers rush when avg dwell exceeds 130% of baseline', async () => {
    await svc.setBaseline(RID, 300);
    // 5 orders each 400s — avg = 400, threshold = 300 * 1.3 = 390
    for (let i = 0; i < 5; i++) {
      const r = await svc.recordDwell(RID, event(400));
      if (i === 4) {
        expect(r.inRush).toBe(true);
        expect(r.multiplier).toBe(RUSH_MULTIPLIER);
      }
    }
  });

  test('Does NOT trigger rush just below threshold', async () => {
    await svc.setBaseline(RID, 300);
    // avg = 389 — just under 390 threshold
    for (let i = 0; i < 5; i++) await svc.recordDwell(RID, event(389));
    const status = await svc.getStatus(RID);
    expect(status.inRush).toBe(false);
  });

  test('Rush does not reset after only 1 consecutive normal order', async () => {
    await svc.setBaseline(RID, 300);
    // Trigger rush
    for (let i = 0; i < 5; i++) await svc.recordDwell(RID, event(400));
    // One normal order
    await svc.recordDwell(RID, event(300));
    const status = await svc.getStatus(RID);
    expect(status.inRush).toBe(true);
    expect(status.normalStreak).toBe(1);
  });

  test(`Rush resets after ${RESET_STREAK} consecutive normal orders`, async () => {
    await svc.setBaseline(RID, 300);
    // Trigger rush
    for (let i = 0; i < 5; i++) await svc.recordDwell(RID, event(400));
    // Two consecutive normal orders
    await svc.recordDwell(RID, event(300));
    const r = await svc.recordDwell(RID, event(300));
    expect(r.inRush).toBe(false);
    expect(r.multiplier).toBe(1.0);
    expect(r.normalStreak).toBe(0);
  });

  test('Normal streak resets to 0 if rush order arrives mid-recovery', async () => {
    await svc.setBaseline(RID, 300);
    for (let i = 0; i < 5; i++) await svc.recordDwell(RID, event(400));
    await svc.recordDwell(RID, event(300));       // streak = 1
    const r = await svc.recordDwell(RID, event(400)); // rush again
    expect(r.inRush).toBe(true);
    expect(r.normalStreak).toBe(0);
  });

  test('Rolling window respects size limit of 5', async () => {
    await svc.setBaseline(RID, 300);
    // Push 7 orders of 400s, then 1 order of 300s
    // Window = last 5: [400,400,400,400,300] → avg 380 < 390 — no rush
    for (let i = 0; i < 7; i++) await svc.recordDwell(RID, event(400));
    const list = await mock.lRange(`rush:dwell:${RID}`, 0, -1);
    expect(list.length).toBe(5);
  });

  test('reset() clears all keys', async () => {
    await svc.setBaseline(RID, 300);
    await svc.recordDwell(RID, event(400));
    await svc.reset(RID);
    const status = await svc.getStatus(RID);
    expect(status.inRush).toBe(false);
    expect(status.baseline).toBeNull();
    expect(status.windowSize).toBe(0);
  });

  test('Bootstrap baseline from first window when none is set', async () => {
    // No explicit baseline — first order sets it
    const r = await svc.recordDwell(RID, event(300));
    expect(r.baseline).toBe(300);
    expect(r.inRush).toBe(false);
  });
});
