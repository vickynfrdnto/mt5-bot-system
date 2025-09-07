import React from 'react'
import Header from './components/Header'
import OverviewCards from './components/DashboardOverview'
import TradingConfiguration from './components/TradingConfiguration'
import SystemStatus from './components/SystemStatus'
import PerformanceChart from './components/PerformanceChart'
import OpenPositions from './components/OpenPositions'
import TradingLogs from './components/TradingLogs'
import BotStatus from './components/BotStatus'

export default function App() {
  return (
    <div className="min-h-screen">
      <Header />
      <main className="container mx-auto px-4 py-8">
        <OverviewCards />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
          <div className="lg:col-span-2">
            <TradingConfiguration />
            <BotStatus />
          </div>
          <SystemStatus />
        </div>

        <PerformanceChart />
        <OpenPositions />
        <TradingLogs />
      </main>
    </div>
  )
}