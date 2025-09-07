import React, { useEffect, useState } from 'react';
const API_BASE = 'http://localhost:3000';

export default function OpenPositions(){
  const [positions, setPositions] = useState([]);

  useEffect(() => {
    let es;
    try {
      es = new EventSource(`${API_BASE}/api/stream`);
      es.addEventListener('positions', e => setPositions(JSON.parse(e.data||'[]') || []));
    } catch (_) {}

    (async () => {
      try {
        const r = await fetch(`${API_BASE}/api/positions`);
        const j = await r.json();
        setPositions(j || []);
      } catch(_) {}
    })();

    return ()=> es?.close();
  }, []);

  return (
    <div className="card bg-white rounded-xl p-6 mb-8">
      <h2 className="text-xl font-bold mb-6">Open Positions</h2>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200">
          <thead>
            <tr className="bg-gray-50">
              {['Symbol','Type','Volume','Open Price','Current Price','Profit','Actions'].map(h => (
                <th key={h} className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-200">
            {positions.length === 0 ? (
              <tr><td className="px-6 py-4" colSpan={7}>No positions</td></tr>
            ) : positions.map((p,i) => (
              <tr key={i}>
                <td className="px-6 py-4 whitespace-nowrap">
                  <div className="flex items-center">
                    <div className="bg-blue-100 p-2 rounded-lg mr-3">
                      <i className="fas fa-chart-area text-blue-600"></i>
                    </div>
                    <span className="font-medium">{p.symbol}</span>
                  </div>
                </td>
                <td className="px-6 py-4 whitespace-nowrap">
                  <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${p.type === 0 ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>
                    {p.type === 0 ? 'BUY' : 'SELL'}
                  </span>
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{p.volume}</td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{p.price_open}</td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{p.price_current ?? p.price}</td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-success font-medium">{p.profit}</td>
                <td className="px-6 py-4 whitespace-nowrap text-sm">
                  <button className="text-accent hover:text-blue-600 mr-3"><i className="fas fa-edit"></i></button>
                  <button className="text-red-500 hover:text-red-700"><i className="fas fa-times"></i></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}