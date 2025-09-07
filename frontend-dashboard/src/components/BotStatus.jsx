import React, { useEffect, useState } from "react";
import { getBotStatus, getOpenPositions } from "../services/botService";
import { LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer } from "recharts";

const BotStatus = () => {
  const [status, setStatus] = useState(null);
  const [positions, setPositions] = useState([]);
  const [profitHistory, setProfitHistory] = useState([]);

  const fetchData = async () => {
    const s = await getBotStatus();
    const p = await getOpenPositions();
    if (s) {
      setStatus(s);
      setProfitHistory(prev => [...prev.slice(-20), { time: new Date().toLocaleTimeString(), profit: s.profit || 0 }]);
    }
    if (p) setPositions(p);
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 3000); // polling 3 detik
    return () => clearInterval(interval);
  }, []);

  if (!status) return <p>Loading bot status...</p>;

  return (
    <div className="p-4 bg-gray-100 rounded shadow space-y-4">
      <h2 className="text-lg font-bold">🤖 Bot Status</h2>
      <p><strong>Status:</strong> {status.ai_running ? "ON" : "OFF"}</p>
      <p><strong>AI Name:</strong> {status.ai_status}</p>
      <p><strong>Last Action:</strong> {status.last_action || "-"}</p>
      <p><strong>Profit/Loss:</strong> {status.profit?.toFixed(2) || 0}</p>

      <div>
        <h3 className="font-semibold">Open Positions</h3>
        {positions.length === 0 ? (
          <p>No positions</p>
        ) : (
          <ul className="list-disc list-inside">
            {positions.map((p) => (
              <li key={p.ticket}>
                {p.symbol} | {p.type.toUpperCase()} | Lot: {p.volume} | P/L: {p.profit}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <h3 className="font-semibold">Profit/Loss Chart</h3>
        <ResponsiveContainer width="100%" height={200}>
          <LineChart data={profitHistory}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="time" />
            <YAxis />
            <Tooltip />
            <Line type="monotone" dataKey="profit" stroke={profitHistory[profitHistory.length-1]?.profit >= 0 ? "#16a34a" : "#dc2626"} strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div>
        <h3 className="font-semibold">AI Signal History</h3>
        <ul className="list-disc list-inside">
          {Object.entries(status.details || {}).map(([symbol, info]) => (
            <li key={symbol}>
              {symbol}: <span className={info.action === "buy" ? "text-green-600" : info.action === "sell" ? "text-red-600" : "text-gray-600"}>
                {info.action || "-"}
              </span> (SMA{info.sma_fast?.toFixed(2)}/{info.sma_slow?.toFixed(2)}) Price: {info.price?.toFixed(2) || "-"}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
};

export default BotStatus;