/**
 * Kitchen Rush HTTP API
 * POST /dwell/:restaurantId   – record a dwell event
 * GET  /status/:restaurantId  – query current rush status
 * POST /baseline/:restaurantId – set historical baseline
 * DELETE /reset/:restaurantId – reset all state
 */

const express = require('express');
const { KitchenRushService } = require('./kitchenRush');

const PORT      = process.env.PORT      || 3000;
const REDIS_URL = process.env.REDIS_URL || 'redis://localhost:6379';

const app     = express();
const service = new KitchenRushService({ url: REDIS_URL });

app.use(express.json());

// POST /dwell/:restaurantId
// Body: { arrivalTime: <unix s or ms>, pickupTime: <unix s or ms> }
app.post('/dwell/:restaurantId', async (req, res) => {
  const { restaurantId } = req.params;
  const { arrivalTime, pickupTime } = req.body;
  if (arrivalTime == null || pickupTime == null)
    return res.status(400).json({ error: 'arrivalTime and pickupTime are required' });
  try {
    const result = await service.recordDwell(restaurantId, { arrivalTime, pickupTime });
    res.json(result);
  } catch (err) { res.status(500).json({ error: err.message }); }
});

// GET /status/:restaurantId
app.get('/status/:restaurantId', async (req, res) => {
  try { res.json(await service.getStatus(req.params.restaurantId)); }
  catch (err) { res.status(500).json({ error: err.message }); }
});

// POST /baseline/:restaurantId  { baseline: <seconds> }
app.post('/baseline/:restaurantId', async (req, res) => {
  const { baseline } = req.body;
  if (baseline == null || isNaN(baseline))
    return res.status(400).json({ error: 'baseline (seconds) is required' });
  try {
    await service.setBaseline(req.params.restaurantId, parseFloat(baseline));
    res.json({ ok: true, baseline: parseFloat(baseline) });
  } catch (err) { res.status(500).json({ error: err.message }); }
});

// DELETE /reset/:restaurantId
app.delete('/reset/:restaurantId', async (req, res) => {
  try { await service.reset(req.params.restaurantId); res.json({ ok: true }); }
  catch (err) { res.status(500).json({ error: err.message }); }
});

(async () => {
  await service.connect();
  app.listen(PORT, () => console.log(`[API] Listening on http://localhost:${PORT}`));
})();
