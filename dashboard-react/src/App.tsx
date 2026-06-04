import { useEffect, useState, useRef } from 'react'
import { Activity, Users, Percent, Clock, AlertTriangle, RefreshCw } from 'lucide-react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
  Funnel,
  FunnelChart,
  LabelList
} from 'recharts'
import './index.css'

interface Metrics {
  unique_visitors: number
  conversion_rate: number
  avg_dwell_ms: number
  queue_depth: number
  transactions: number
  abandonment_rate: number
}

interface FunnelData {
  entry: { count: number }
  zone_visit: { count: number }
  billing_queue: { count: number }
  purchase: { count: number }
}

interface HeatmapItem {
  zone_id: string
  frequency_normalized: number
  dwell_normalized: number
}

interface Anomaly {
  severity: string
  description: string
  suggested_action: string
}

function App() {
  const [metrics, setMetrics] = useState<Metrics | null>(null)
  const [funnel, setFunnel] = useState<FunnelData | null>(null)
  const [heatmap, setHeatmap] = useState<HeatmapItem[]>([])
  const [anomalies, setAnomalies] = useState<Anomaly[]>([])
  const [connected, setConnected] = useState(false)
  const ws = useRef<WebSocket | null>(null)

  useEffect(() => {
    const connect = () => {
      ws.current = new WebSocket('ws://localhost:8000/ws/metrics')
      
      ws.current.onopen = () => {
        setConnected(true)
      }

      ws.current.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          if (data.type === 'UPDATE') {
            if (data.metrics) setMetrics(data.metrics)
            if (data.funnel) setFunnel(data.funnel)
            if (data.heatmap && data.heatmap.heatmap) setHeatmap(data.heatmap.heatmap)
            if (data.anomalies && data.anomalies.anomalies) setAnomalies(data.anomalies.anomalies)
          }
        } catch (e) {
          console.error("Failed to parse websocket message", e)
        }
      }

      ws.current.onclose = () => {
        setConnected(false)
        setTimeout(connect, 3000)
      }
    }

    connect()

    return () => {
      if (ws.current) {
        ws.current.close()
      }
    }
  }, [])

  const funnelDataRecharts = funnel ? [
    { name: 'Entry', value: funnel.entry.count, fill: '#8a2be2' },
    { name: 'Zone Visit', value: funnel.zone_visit.count, fill: '#9932cc' },
    { name: 'Billing', value: funnel.billing_queue.count, fill: '#ba55d3' },
    { name: 'Purchase', value: funnel.purchase.count, fill: '#da70d6' }
  ] : []

  return (
    <div className="dashboard-container">
      <header className="header">
        <h1>Live Store Intelligence</h1>
        <div className="status-indicator">
          <div className={`status-dot ${connected ? 'connected' : ''}`} />
          {connected ? 'Live' : 'Reconnecting...'}
        </div>
      </header>

      <div className="grid-metrics">
        <div className="card">
          <div className="metric-title"><Users size={16} style={{display: 'inline', marginRight: '8px'}}/>Unique Visitors</div>
          <div className="metric-value">{metrics?.unique_visitors || 0}</div>
        </div>
        <div className="card">
          <div className="metric-title"><Percent size={16} style={{display: 'inline', marginRight: '8px'}}/>Conversion Rate</div>
          <div className="metric-value">{metrics?.conversion_rate || 0}%</div>
        </div>
        <div className="card">
          <div className="metric-title"><Clock size={16} style={{display: 'inline', marginRight: '8px'}}/>Avg Dwell (ms)</div>
          <div className="metric-value">{metrics?.avg_dwell_ms.toFixed(0) || 0}</div>
        </div>
        <div className="card">
          <div className="metric-title"><Activity size={16} style={{display: 'inline', marginRight: '8px'}}/>POS Transactions</div>
          <div className="metric-value">{metrics?.transactions || 0}</div>
        </div>
      </div>

      <div className="grid-charts">
        <div className="card">
          <h3 className="chart-title">Conversion Funnel</h3>
          <div style={{ height: '300px' }}>
            {funnelDataRecharts.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <FunnelChart>
                  <Tooltip />
                  <Funnel
                    dataKey="value"
                    data={funnelDataRecharts}
                    isAnimationActive
                  >
                    <LabelList position="right" fill="#fff" stroke="none" dataKey="name" />
                    <LabelList position="center" fill="#fff" stroke="none" dataKey="value" />
                  </Funnel>
                </FunnelChart>
              </ResponsiveContainer>
            ) : <div className="no-data">Awaiting events...</div>}
          </div>
        </div>

        <div className="card">
          <h3 className="chart-title">Anomalies & Alerts</h3>
          <div className="anomaly-list">
            {anomalies.length > 0 ? (
              anomalies.map((anom, idx) => (
                <div key={idx} className="anomaly-item">
                  <h4><AlertTriangle size={16} style={{display: 'inline', marginRight: '6px', verticalAlign: 'text-bottom'}}/> {anom.severity}</h4>
                  <p>{anom.description}</p>
                  <p className="action">Action: {anom.suggested_action}</p>
                </div>
              ))
            ) : (
              <div style={{ background: 'rgba(50,255,50,0.1)', padding: '15px', borderLeft: '4px solid #00ff00', borderRadius: '4px', color: '#bcf5bc' }}>
                ✅ System Normal: No anomalies detected.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <h3 className="chart-title">Zone Traffic Heatmap</h3>
        <div style={{ height: '300px' }}>
          {heatmap.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={heatmap}>
                <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                <XAxis dataKey="zone_id" stroke="#888" />
                <YAxis stroke="#888" />
                <Tooltip contentStyle={{backgroundColor: '#1e2130', border: 'none', color: '#fff'}} />
                <Legend />
                <Bar dataKey="frequency_normalized" name="Frequency" fill="#00d2ff" />
                <Bar dataKey="dwell_normalized" name="Dwell Time" fill="#3a7bd5" />
              </BarChart>
            </ResponsiveContainer>
          ) : <div className="no-data">Awaiting heatmap data...</div>}
        </div>
      </div>
    </div>
  )
}

export default App
