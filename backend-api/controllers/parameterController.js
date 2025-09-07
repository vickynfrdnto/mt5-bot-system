exports.getParameters = (req, res) => {
  const params = [
    { symbol: "XAUUSD", action: "ai", lot: 0.01, take_profit: 50, stop_loss: 30 }
  ];
  res.json({
    enabled: true,       
    ai_enabled: true,    
    pairs: params
  });
};
