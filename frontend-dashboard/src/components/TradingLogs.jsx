import React, { useEffect, useState } from 'react';
const API_BASE = 'http://localhost:3000';

export default function TradingLogs(){
  const [logs, setLogs] = useState([]);
  useEffect(()=> {
    let es;
    try {
      es = new EventSource(`${API_BASE}/api/stream`);
      es.addEventListener('report', e => {
        const r = JSON.parse(e.data || '{}');
        setLogs(prev => [r, ...prev].slice(0, 200));
      });
    } catch (_) {}
    (async ()=> {
      try {
        const r = await fetch(`${API_BASE}/api/report`);
        const arr = await r.json();
        setLogs((arr||[]).slice().reverse().slice(0,200));
      } catch(_) {}
    })();
    return ()=> es?.close();
  }, []);

  return (
    <div className="card bg-white rounded-xl p-6">
      <h2 className="text-xl font-bold mb-6">Trading Logs</h2>
      <div className="space-y-4">
        {logs.length === 0 ? <div className="text-gray-400">No logs yet</div> : logs.map((l,i)=>(
          <div key={i} className="flex items-start p-4 bg-gray-50 rounded-lg">
            <div className="bg-blue-100 p-2 rounded-full mr-3">
              <i className="fas fa-check-circle text-blue-600"></i>
            </div>
            <div className="flex-1">
              <div className="flex justify-between">
                <h4 className="font-medium">{l.title || `${l.action?.toUpperCase?.() || ''} ${l.symbol || ''}`}</h4>
                <span className="text-sm text-gray-500">{new Date(l.timestamp || Date.now()).toLocaleString()}</span>
              </div>
              <p className="text-sm text-gray-600 mt-1">{l.message || JSON.stringify(l.result || l, null, 2)}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}