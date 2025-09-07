import React, { useEffect, useState } from 'react';
const API_BASE = 'http://localhost:3000';

export default function DashboardOverview(){
  const [account, setAccount] = useState(null);

  useEffect(() => {
    let es;
    const connect = () => {
      try {
        es = new EventSource(`${API_BASE}/api/stream`);
        es.addEventListener('account', (e) => {
          setAccount(JSON.parse(e.data || '{}'));
        });
      } catch (_) {}
    };
    connect();

    // initial fetch & fallback
    (async () => {
      try {
        const r = await fetch(`${API_BASE}/api/account`);
        setAccount(await r.json());
      } catch(_) {}
    })();

    return () => es?.close();
  }, []);

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
      <div className="card bg-white rounded-xl p-6">
        <div className="flex justify-between items-start">
          <div>
            <p className="text-gray-500 text-sm">Account Balance</p>
            <h3 className="text-2xl font-bold mt-1">{account?.balance ? `$${Number(account.balance).toFixed(2)}` : '—'}</h3>
            <p className="text-success text-sm mt-1"><i className="fas fa-arrow-up mr-1"></i> {account?.dailyChangePct ? `${account.dailyChangePct}% today` : '+0.0% today'}</p>
          </div>
          <div className="bg-blue-100 p-3 rounded-lg">
            <i className="fas fa-wallet text-accent text-xl"></i>
          </div>
        </div>
      </div>

      <div className="card bg-white rounded-xl p-6">
        <div className="flex justify-between items-start">
          <div>
            <p className="text-gray-500 text-sm">Active Positions</p>
            <h3 className="text-2xl font-bold mt-1">{account?.open_positions_count ?? '—'}</h3>
            <p className="text-gray-500 text-sm mt-1">Max: {account?.max_positions ?? 10} positions</p>
          </div>
          <div className="bg-green-100 p-3 rounded-lg">
            <i className="fas fa-chart-line text-success text-xl"></i>
          </div>
        </div>
      </div>

      <div className="card bg-white rounded-xl p-6">
        <div className="flex justify-between items-start">
          <div>
            <p className="text-gray-500 text-sm">Today's P&amp;L</p>
            <h3 className="text-2xl font-bold mt-1 text-success">{account?.today_pl ? `$${Number(account.today_pl).toFixed(2)}` : '+$0.00'}</h3>
            <p className="text-gray-500 text-sm mt-1">{account?.today_trades ?? 0} trades executed</p>
          </div>
          <div className="bg-yellow-100 p-3 rounded-lg">
            <i className="fas fa-coins text-warning text-xl"></i>
          </div>
        </div>
      </div>

      <div className="card bg-white rounded-xl p-6">
        <div className="flex justify-between items-start">
          <div>
            <p className="text-gray-500 text-sm">Win Rate</p>
            <h3 className="text-2xl font-bold mt-1">{account?.win_rate ? `${account.win_rate}%` : '—'}</h3>
            <p className="text-gray-500 text-sm mt-1">Last 30 days</p>
          </div>
          <div className="bg-purple-100 p-3 rounded-lg">
            <i className="fas fa-percentage text-purple-600 text-xl"></i>
          </div>
        </div>
      </div>
    </div>
  );
}