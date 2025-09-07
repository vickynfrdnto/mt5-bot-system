import React, { useEffect, useState } from 'react';

const API_BASE = 'http://localhost:3000';

export default function Header(){
  const [status, setStatus] = useState('pending'); // active/inactive/pending
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let es;
    const trySSE = () => {
      try {
        es = new EventSource(`${API_BASE}/api/stream`);
        es.addEventListener('open', () => setConnected(true));
        es.addEventListener('error', () => {
          setConnected(false);
          es.close();
        });
        es.addEventListener('bot-status', (e) => {
          const d = JSON.parse(e.data || '{}');
          setStatus(d.connected ? 'active' : 'inactive');
        });
        es.addEventListener('connected', () => setConnected(true));
      } catch (err) {
        setConnected(false);
      }
    };
    trySSE();

    // fallback polling if no SSE
    let pollId;
    setTimeout(() => {
      if (!connected) {
        pollId = setInterval(async () => {
          try {
            const r = await fetch(`${API_BASE}/api/bot-status`);
            const j = await r.json();
            setStatus(j.connected ? 'active' : 'inactive');
          } catch {
            setStatus('inactive');
          }
        }, 3000);
      }
    }, 1000);

    return () => {
      es?.close();
      clearInterval(pollId);
    };
  }, [connected]);

  const getClass = () => status === 'active' ? 'status-indicator status-active' : status === 'inactive' ? 'status-indicator status-inactive' : 'status-indicator status-pending';

  const handleRefresh = async () => {
    try {
      await fetch(`${API_BASE}/api/refresh`, { method: 'POST' });
    } catch (e) {
      console.error('refresh failed', e);
    }
  };

  return (
    <header className="bg-primary text-white shadow-lg">
      <div className="container mx-auto px-4 py-4 flex justify-between items-center">
        <div className="flex items-center space-x-3">
          <div className="bg-white p-2 rounded-lg">
            <i className="fas fa-robot text-accent text-2xl"></i>
          </div>
          <div>
            <h1 className="text-xl font-bold">MT5 Robot AI Trading System</h1>
            <p className="text-sm text-blue-200">Automated Forex Trading Platform</p>
          </div>
        </div>

        <div className="flex items-center space-x-4">
          <div className="flex items-center">
            <span className={`${getClass()} mr-2`} />
            <span>{status === 'active' ? 'System Online' : status === 'inactive' ? 'System Offline' : 'Connecting...'}</span>
          </div>

          <button onClick={handleRefresh} className="bg-accent hover:bg-blue-600 text-white px-4 py-2 rounded-lg transition flex items-center">
            <i className="fas fa-sync-alt mr-2"></i> Refresh
          </button>
        </div>
      </div>
    </header>
  );
}