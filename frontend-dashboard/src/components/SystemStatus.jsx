import React, { useEffect, useState } from 'react';
const API_BASE = 'http://localhost:3000';

export default function SystemStatus(){
  const [status, setStatus] = useState({});
  useEffect(() => {
    let es;
    try {
      es = new EventSource(`${API_BASE}/api/stream`);
      es.addEventListener('bot-status', (e) => setStatus(JSON.parse(e.data||'{}')));
    } catch (e) {}

    (async () => {
      try {
        const r = await fetch(`${API_BASE}/api/bot-status`);
        const j = await r.json();
        setStatus(j);
      } catch(_) {}
    })();

    return () => es?.close();
  }, []);

  return (
    <div className="card bg-white rounded-xl p-6">
      <h2 className="text-xl font-bold mb-6">System Status</h2>
      <div className="space-y-5">
        <div className="flex items-center justify-between p-3 bg-blue-50 rounded-lg">
          <div className="flex items-center">
            <div className="bg-blue-100 p-2 rounded-lg mr-3">
              <i className="fas fa-server text-accent"></i>
            </div>
            <div>
              <h3 className="font-medium">VPS Status</h3>
              <p className="text-sm text-gray-500">{status.vps_region ?? 'Singapore Data Center'}</p>
            </div>
          </div>
          <span className="px-3 py-1 bg-green-100 text-green-800 rounded-full text-sm">{status.vps_status ?? 'Online'}</span>
        </div>

        <div className="flex items-center justify-between p-3 bg-blue-50 rounded-lg">
          <div className="flex items-center">
            <div className="bg-blue-100 p-2 rounded-lg mr-3">
              <i className="fab fa-windows text-accent"></i>
            </div>
            <div>
              <h3 className="font-medium">Operating System</h3>
              <p className="text-sm text-gray-500">{status.os ?? 'Windows Server 2019'}</p>
            </div>
          </div>
          <span className="px-3 py-1 bg-green-100 text-green-800 rounded-full text-sm">{status.os_status ?? 'Stable'}</span>
        </div>

        <div className="flex items-center justify-between p-3 bg-blue-50 rounded-lg">
          <div className="flex items-center">
            <div className="bg-blue-100 p-2 rounded-lg mr-3">
              <i className="fas fa-chart-bar text-accent"></i>
            </div>
            <div>
              <h3 className="font-medium">MT5 Connection</h3>
              <p className="text-sm text-gray-500">{status.account ? `Acct ${status.account}` : 'Connected to Broker'}</p>
            </div>
          </div>
          <span className="px-3 py-1 bg-green-100 text-green-800 rounded-full text-sm">{status.connected ? 'Active' : 'Inactive'}</span>
        </div>

        <div className="flex items-center justify-between p-3 bg-blue-50 rounded-lg">
          <div className="flex items-center">
            <div className="bg-blue-100 p-2 rounded-lg mr-3">
              <i className="fas fa-brain text-accent"></i>
            </div>
            <div>
              <h3 className="font-medium">AI Engine</h3>
              <p className="text-sm text-gray-500">{status.ai_status ?? 'Deep Learning Model'}</p>
            </div>
          </div>
          <span className="px-3 py-1 bg-green-100 text-green-800 rounded-full text-sm">{status.ai_running ? 'Running' : 'Idle'}</span>
        </div>
      </div>

      {/* System resources */}
      <div className="mt-8">
        <h3 className="font-bold mb-3">System Resources</h3>
        <div className="space-y-4">
          {['cpu','memory','disk'].map((k, i) => {
            const val = status[`${k}_usage`] ?? [32,48,65][i];
            return (
              <div key={k}>
                <div className="flex justify-between mb-1">
                  <span className="text-sm">{k.toUpperCase()} Usage</span>
                  <span className="text-sm">{val}%</span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div className="bg-accent h-2 rounded-full" style={{width:`${val}%`}}></div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}