const express = require('express');
const router = express.Router();

// Default botStatus langsung bisa aktif supaya Python bot tidak mati
let botStatus = { connected: true };

// POST dari frontend (tombol Start/Stop)
router.post('/', (req, res) => {
  botStatus = { ...botStatus, ...req.body };
  console.log('[API] Bot Status Received:', botStatus);
  res.status(200).json({ message: 'Status received' });
});

// GET untuk Python bot atau frontend
router.get('/', (req, res) => {
  // fallback jika connected tidak ada
  if (!('connected' in botStatus)) botStatus.connected = true;
  res.status(200).json(botStatus);
});

module.exports = router;