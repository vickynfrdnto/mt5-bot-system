import React, { useEffect, useState } from 'react';

const API_BASE = 'http://localhost:3000';

export default function TradingConfiguration() {
  const [cfg, setCfg] = useState({
    symbol: 'EURUSD',
    lot: 0.01,
    tp: 50,
    sl: 30,
    enabled: false, // default OFF
  });

  // Load config awal dari backend
  useEffect(() => {
    const fetchCfg = async () => {
      try {
        const r = await fetch(`${API_BASE}/api/bot`);
        const j = await r.json();
        const safeSymbol = (j.symbol === 'AUDJPY' || j.symbol === 'EURUSD') ? j.symbol : 'EURUSD';
        setCfg({ ...cfg, ...j, symbol: safeSymbol, enabled: false }); // pastikan OFF
      } catch (e) {
        console.warn('Failed to fetch bot config', e);
      }
    };
    fetchCfg();
  }, []);

  // Simpan config ke backend
  const saveCfg = async (e) => {
    e?.preventDefault?.();
    try {
      await fetch(`${API_BASE}/api/bot`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cfg),
      });
      alert('Config saved');
    } catch (err) {
      alert('Save failed: ' + err.message);
    }
  };

  // Toggle bot ON/OFF
  const toggleBot = async () => {
    const newCfg = { ...cfg, enabled: !cfg.enabled };
    setCfg(newCfg);
    try {
      await fetch(`${API_BASE}/api/bot`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...newCfg, startNow: !cfg.enabled }),
      });
    } catch (e) {
      console.warn('Failed to toggle bot', e);
    }
  };

  return (
    <div className="card bg-white rounded-xl p-6 mb-8">
      <div className="flex justify-between items-center mb-6">
        <h2 className="text-xl font-bold">Trading Configuration</h2>
        <div className="flex items-center">
          <span className="mr-2">Trading Status:</span>
          <label className="toggle-switch">
            <input type="checkbox" checked={cfg.enabled} onChange={toggleBot} />
            <span className="slider"></span>
          </label>
        </div>
      </div>

      <div className="mb-6 p-4 bg-blue-50 rounded-lg flex items-center justify-between">
        <div>
          <h3 className="font-bold text-lg">Bot Trading Status</h3>
          <p className="text-gray-600">Aktifkan atau nonaktifkan bot trading</p>
        </div>
        <button
          onClick={toggleBot}
          className={`px-6 py-3 ${
            cfg.enabled ? 'bg-red-500 hover:bg-red-600' : 'bg-green-500 hover:bg-green-600'
          } text-white rounded-lg font-bold flex items-center transition`}
        >
          <i className="fas fa-power-off mr-2"></i>
          <span>{cfg.enabled ? 'STOP BOT' : 'START BOT'}</span>
        </button>
      </div>

      <form onSubmit={saveCfg} className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div>
          <label className="block text-gray-700 mb-2">Lot Size</label>
          <input
            type="number"
            value={cfg.lot}
            min="0.01"
            step="0.01"
            onChange={(e) => setCfg({ ...cfg, lot: parseFloat(e.target.value) })}
            className="w-full p-3 border border-gray-300 rounded-lg"
          />
        </div>

        <div>
          <label className="block text-gray-700 mb-2">Take Profit (pips)</label>
          <input
            type="number"
            value={cfg.tp}
            onChange={(e) => setCfg({ ...cfg, tp: parseFloat(e.target.value) })}
            className="w-full p-3 border border-gray-300 rounded-lg"
          />
        </div>

        <div>
          <label className="block text-gray-700 mb-2">Stop Loss (pips)</label>
          <input
            type="number"
            value={cfg.sl}
            onChange={(e) => setCfg({ ...cfg, sl: parseFloat(e.target.value) })}
            className="w-full p-3 border border-gray-300 rounded-lg"
          />
        </div>

        <div>
          <label className="block text-gray-700 mb-2">Symbol</label>
          <select
            value={cfg.symbol}
            onChange={(e) => setCfg({ ...cfg, symbol: e.target.value })}
            className="w-full p-3 border border-gray-300 rounded-lg"
          >
            <option value="EURUSD">EURUSD</option>
            <option value="AUDJPY">AUDJPY</option>
          </select>
        </div>

        <div className="md:col-span-2 flex justify-end space-x-3 mt-4">
          <button
            type="button"
            onClick={() => setCfg({ symbol: 'EURUSD', lot: 0.1, tp: 50, sl: 30, enabled: false })}
            className="px-5 py-2 border border-gray-300 rounded-lg hover:bg-gray-50"
          >
            Reset to Default
          </button>
          <button
            type="submit"
            className="px-5 py-2 bg-blue-500 hover:bg-blue-600 text-white rounded-lg transition flex items-center"
          >
            <i className="fas fa-save mr-2"></i> Save Configuration
          </button>
        </div>
      </form>
    </div>
  );
}