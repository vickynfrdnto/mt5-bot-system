let botConfig = {
  symbol: ["XAUUSD"],
  lot: 0.01,
  tp: 20,
  sl: 30,
  enabled: true,
};

exports.getConfig = (req, res) => {
  res.json(botConfig);
};

exports.updateConfig = (req, res) => {
  const { symbol, lot, tp, sl, enabled } = req.body;
  botConfig = { symbol, lot, tp, sl, enabled };
  console.log("✅ Config updated:", botConfig);
  res.json({ message: "Config updated", data: botConfig });
};

let botRunning = false;

exports.getStatus = (req, res) => {
  res.json({ status: botRunning ? "ON" : "OFF" });
};

exports.startBot = (req, res) => {
  if (!botRunning) {
    botRunning = true;
    // logika bot start
    console.log("🤖 Bot started!");
  }
  res.json({ status: "ON" });
};

exports.stopBot = (req, res) => {
  botRunning = false;
  console.log("🛑 Bot stopped!");
  res.json({ status: "OFF" });
};