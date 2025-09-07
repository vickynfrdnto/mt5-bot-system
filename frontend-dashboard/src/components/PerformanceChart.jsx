  import React, { useEffect, useState } from 'react'
  import { Line } from 'react-chartjs-2'
  import {
    Chart as ChartJS,
    CategoryScale, LinearScale, PointElement, LineElement, Title, Tooltip, Legend
  } from 'chart.js'
  ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Title, Tooltip, Legend)

  const API_BASE = 'http://localhost:3000';

  export default function PerformanceChart(){
    const [data, setData] = useState({
      labels: ['T-5','T-4','T-3','T-2','T-1','Now'],
      datasets: [{ label: 'Equity', data: [20000,20500,20300,21000,21200,21500], tension: 0.3, fill: true }]
    });

    useEffect(()=> {
      let es;
      try {
        es = new EventSource(`${API_BASE}/api/stream`);
        es.addEventListener('report', e => {
          const r = JSON.parse(e.data || '{}');
          // build a naive equity series from reports result (backend should include equity)
          // If backend sends { equity: 12345 } in report.result, use it
          setData(prev => {
            const labels = [...prev.labels.slice(-19), new Date().toLocaleTimeString()];
            const lastVal = prev.datasets[0].data.slice(-1)[0] || 20000;
            const nextVal = (r.result && r.result.equity) ? r.result.equity : lastVal + (Math.random()-0.4)*200;
            const values = [...prev.datasets[0].data.slice(-19), nextVal];
            return { labels, datasets: [{ ...prev.datasets[0], data: values }] };
          });
        });
      } catch (_) {}

      (async () => {
        try {
          const res = await fetch(`${API_BASE}/api/report`);
          const arr = await res.json();
          // try to extract equity series
          const values = arr.slice(-20).map(r => (r.result && r.result.equity) ? r.result.equity : null).filter(Boolean);
          if (values.length) {
            setData({ labels: values.map((_,i)=>i+''), datasets:[{label:'Equity', data: values, tension:0.3, fill:true}]});
          }
        } catch(_) {}
      })();

      return ()=> es?.close()
    }, [])

    return (
      <div className="card bg-white rounded-xl p-6 mb-8">
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-bold">Performance Chart</h2>
          <div className="flex space-x-2">
            <button className="px-3 py-1 bg-gray-100 hover:bg-gray-200 rounded-lg text-sm">1D</button>
            <button className="px-3 py-1 bg-gray-100 hover:bg-gray-200 rounded-lg text-sm">1W</button>
            <button className="px-3 py-1 bg-accent text-white rounded-lg text-sm">1M</button>
            <button className="px-3 py-1 bg-gray-100 hover:bg-gray-200 rounded-lg text-sm">3M</button>
            <button className="px-3 py-1 bg-gray-100 hover:bg-gray-200 rounded-lg text-sm">1Y</button>
          </div>
        </div>

        <div className="chart-container">
          <Line data={data} options={{ responsive:true, maintainAspectRatio:false }} />
        </div>
      </div>
    );
  }