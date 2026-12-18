import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  BookOpen,
  Cpu,
  GraduationCap,
  LogOut,
  MessageSquareText,
  Radio,
  ShieldCheck,
  Sparkles,
  Wifi,
  WifiOff,
} from 'lucide-react'
import {
  buildDashboardWsUrl,
  clearPin,
  fetchDocuments,
  fetchLogs,
  fetchRobotStatus,
  getSavedPin,
  savePin,
  verifyPin,
} from './api'
import { ActivityLogPanel } from './components/ActivityLogPanel'
import { RagManagerPanel } from './components/RagManagerPanel'
import { RobotControlPanel } from './components/RobotControlPanel'
import type { DocumentMetadata, InteractionLog, RobotStatus } from './types'

const SCHOOL_NAME = 'Pujniya Golwalkar Guruji AI Public School'
const ROBOT_NAME = 'Pujniya Golwalkar Guruji AI Public School AI Teacher'

const DEFAULT_STATUS: RobotStatus = {
  connected: false,
  state: 'offline',
  muted: false,
  active_standard: 'All',
  last_language: 'en',
  mic_rms: 0,
  robot_ip: null,
  uptime_sec: 0,
}

type MobileTab = 'controls' | 'rag' | 'logs'

function formatUptime(sec: number): string {
  if (!sec || sec < 0) return '00:00'
  const hrs = Math.floor(sec / 3600)
  const mins = Math.floor((sec % 3600) / 60)
  const secs = sec % 60
  if (hrs > 0) {
    return `${String(hrs).padStart(2, '0')}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(false)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [pinInput, setPinInput] = useState('')
  const [authError, setAuthError] = useState('')

  const [status, setStatus] = useState<RobotStatus>(DEFAULT_STATUS)
  const [wsLive, setWsLive] = useState(false)
  const [documents, setDocuments] = useState<DocumentMetadata[]>([])
  const [logs, setLogs] = useState<InteractionLog[]>([])
  const [activeTab, setActiveTab] = useState<MobileTab>('controls')
  const [toast, setToast] = useState<{ text: string; isError: boolean } | null>(
    null,
  )

  const wsRef = useRef<WebSocket | null>(null)

  const notify = useCallback((text: string, isError = false) => {
    setToast({ text, isError })
    window.setTimeout(() => {
      setToast((curr) => (curr?.text === text ? null : curr))
    }, 3200)
  }, [])

  const loadInitialData = useCallback(async () => {
    try {
      const [s, docs, recentLogs] = await Promise.all([
        fetchRobotStatus(),
        fetchDocuments(),
        fetchLogs(50),
      ])
      setStatus(s)
      setDocuments(docs)
      setLogs(recentLogs)
    } catch (err) {
      notify((err as Error).message, true)
    }
  }, [notify])

  useEffect(() => {
    let active = true
    const init = async () => {
      try {
        await verifyPin(getSavedPin())
        if (active) setAuthenticated(true)
      } catch {
        if (active) setAuthenticated(false)
      } finally {
        if (active) setCheckingAuth(false)
      }
    }
    init()
    return () => {
      active = false
    }
  }, [])

  // Live 1-second uptime ticker while robot is connected
  useEffect(() => {
    if (!authenticated || !status.connected) return
    const timer = window.setInterval(() => {
      setStatus((prev) =>
        prev.connected ? { ...prev, uptime_sec: prev.uptime_sec + 1 } : prev,
      )
    }, 1000)
    return () => window.clearInterval(timer)
  }, [authenticated, status.connected])

  useEffect(() => {
    if (!authenticated) return
    loadInitialData()

    let closedByUser = false
    let reconnectTimer: number | undefined

    const connectWs = () => {
      const ws = new WebSocket(buildDashboardWsUrl())
      wsRef.current = ws

      ws.onopen = () => {
        setWsLive(true)
        loadInitialData()
      }

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data)
          if (msg.type === 'status') {
            setStatus(msg)
          } else if (msg.type === 'meter') {
            setStatus((prev) => ({ ...prev, mic_rms: msg.mic_rms }))
          } else if (msg.type === 'log' && msg.log) {
            setLogs((prev) => [msg.log, ...prev].slice(0, 50))
          } else if (msg.type === 'error' && msg.message) {
            notify(msg.message, true)
          }
        } catch {
          // ignore malformed messages
        }
      }

      ws.onclose = () => {
        setWsLive(false)
        if (!closedByUser) {
          reconnectTimer = window.setTimeout(connectWs, 2500)
        }
      }
    }

    connectWs()
    return () => {
      closedByUser = true
      setWsLive(false)
      if (reconnectTimer) window.clearTimeout(reconnectTimer)
      wsRef.current?.close()
    }
  }, [authenticated, loadInitialData, notify])

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setAuthError('')
    try {
      await verifyPin(pinInput)
      savePin(pinInput)
      setAuthenticated(true)
      setPinInput('')
    } catch (err) {
      setAuthError((err as Error).message)
    }
  }

  const handleLogout = () => {
    clearPin()
    wsRef.current?.close()
    setAuthenticated(false)
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-4">
        <div className="relative flex h-16 w-16 items-center justify-center">
          <div className="absolute inset-0 rounded-full border-[3px] border-slate-200 border-t-blue-600 animate-spin" />
          <Cpu className="h-7 w-7 text-blue-600" />
        </div>
        <p className="font-mono-tech text-xs font-bold uppercase tracking-[0.25em] text-blue-700">
          Initializing System...
        </p>
      </div>
    )
  }

  if (!authenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4 py-10">
        <form
          onSubmit={handleLogin}
          className="sharp-card-accent w-full max-w-md rounded-2xl p-7"
        >
          <div className="mb-6 flex flex-col items-center text-center">
            <div className="mb-4 flex h-24 w-24 items-center justify-center overflow-hidden rounded-2xl border-2 border-blue-600 bg-white p-1.5 shadow-md">
              <img
                src="/school-logo.jpg"
                alt={SCHOOL_NAME}
                className="h-full w-full object-contain"
              />
            </div>
            <span className="font-mono-tech rounded-md bg-blue-600 px-3 py-1 text-[10px] font-bold uppercase tracking-[0.18em] text-white">
              Admin Security Gate
            </span>
            <h1 className="font-display mt-3 text-lg font-extrabold tracking-wide text-slate-950">
              {SCHOOL_NAME}
            </h1>
            <p className="mt-1 text-xs font-bold text-violet-700">
              {ROBOT_NAME}
            </p>
          </div>

          <div className="space-y-3">
            <label className="font-mono-tech block text-[11px] font-bold uppercase tracking-wider text-slate-700">
              Administrator PIN
            </label>
            <input
              type="password"
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              placeholder="Enter Security PIN"
              className="font-mono-tech w-full rounded-xl border-2 border-slate-300 bg-slate-50 px-4 py-3 text-sm font-semibold tracking-widest text-slate-950 placeholder:tracking-normal placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
              autoFocus
            />

            {authError && (
              <p className="font-mono-tech rounded-lg border-2 border-red-500 bg-red-50 px-3 py-2 text-xs font-bold text-red-700">
                {authError}
              </p>
            )}

            <button
              type="submit"
              className="font-display mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 py-3 text-sm font-bold tracking-wider text-white shadow-md transition hover:bg-blue-700 active:scale-[0.99]"
            >
              <ShieldCheck className="h-4 w-4" />
              UNLOCK COMMAND CENTER
            </button>
          </div>
        </form>
      </div>
    )
  }

  const totalChunks = documents.reduce((acc, d) => acc + d.chunk_count, 0)
  const voiceAboveThreshold = status.mic_rms >= 550 && !status.muted

  return (
    <div className="min-h-screen pb-10">
      {/* Crisp High-Contrast Sticky Header */}
      <header className="sticky top-0 z-30 border-b-2 border-slate-200 bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <div className="relative flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-xl border-2 border-blue-600 bg-white p-1 shadow-sm">
              <img
                src="/school-logo.jpg"
                alt={SCHOOL_NAME}
                className="h-full w-full object-contain"
              />
              <span
                className={`absolute -right-0.5 -top-0.5 h-3.5 w-3.5 rounded-full border-2 border-white transition-colors ${
                  status.connected ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'
                }`}
              />
            </div>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-display truncate text-sm font-extrabold tracking-wide text-slate-950 sm:text-base">
                  {SCHOOL_NAME}
                </h1>
                <span className="font-mono-tech hidden items-center gap-1 rounded-md bg-violet-600 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white sm:inline-flex">
                  <Sparkles className="h-3 w-3" /> Std 1–12
                </span>
              </div>
              <p className="truncate text-xs font-bold text-blue-600">
                {ROBOT_NAME} •{' '}
                <span className="font-semibold text-slate-600">
                  English • हिंदी • मराठी
                </span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`font-mono-tech hidden items-center gap-1.5 rounded-lg border-2 px-2.5 py-1.5 text-[11px] font-bold sm:inline-flex ${
                wsLive
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                  : 'border-amber-300 bg-amber-50 text-amber-800'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  wsLive ? 'bg-emerald-500 animate-ping' : 'bg-amber-500'
                }`}
              />
              {wsLive ? 'LIVE SYNC' : 'RECONNECTING'}
            </span>

            <button
              type="button"
              onClick={handleLogout}
              className="font-mono-tech inline-flex items-center gap-1.5 rounded-xl border-2 border-slate-300 bg-white px-3.5 py-1.5 text-xs font-bold uppercase tracking-wider text-slate-800 transition hover:border-red-600 hover:bg-red-600 hover:text-white"
            >
              <LogOut className="h-3.5 w-3.5" /> Lock
            </button>
          </div>
        </div>
      </header>

      {toast && (
        <div className="fixed bottom-5 right-5 z-50">
          <div
            className={`font-mono-tech rounded-xl border-2 px-4 py-2.5 text-xs font-bold tracking-wide text-white shadow-xl ${
              toast.isError
                ? 'border-red-700 bg-red-600'
                : 'border-slate-900 bg-slate-950'
            }`}
          >
            {toast.text}
          </div>
        </div>
      )}

      <main className="mx-auto max-w-[1440px] space-y-5 px-4 pt-5 sm:px-6">
        {/* Reactive Live Telemetry Strip */}
        <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="sharp-card flex items-center justify-between rounded-2xl px-4 py-3">
            <div>
              <p className="font-mono-tech text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Robot Uplink
              </p>
              <p className="mt-0.5 flex items-center gap-1.5 text-sm font-extrabold text-slate-950">
                {status.connected ? (
                  <>
                    <Wifi className="h-4 w-4 text-emerald-600" />
                    <span className="text-emerald-700">ONLINE</span>
                  </>
                ) : (
                  <>
                    <WifiOff className="h-4 w-4 text-slate-400" />
                    <span className="text-slate-600">OFFLINE</span>
                  </>
                )}
              </p>
            </div>
            <span className="font-mono-tech rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-bold text-slate-800">
              {formatUptime(status.uptime_sec)}
            </span>
          </div>

          <div className="sharp-card flex items-center justify-between rounded-2xl px-4 py-3">
            <div>
              <p className="font-mono-tech text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Mic Signal
              </p>
              <p className="mt-0.5 flex items-center gap-1.5 text-sm font-extrabold text-slate-950">
                <Activity
                  className={`h-4 w-4 ${
                    voiceAboveThreshold ? 'text-blue-600 animate-pulse' : 'text-slate-400'
                  }`}
                />
                <span>{status.muted ? 'MUTED' : voiceAboveThreshold ? 'VOICE ACTIVE' : 'QUIET'}</span>
              </p>
            </div>
            <span
              className={`font-mono-tech rounded-lg px-2.5 py-1 text-xs font-bold ${
                voiceAboveThreshold
                  ? 'bg-blue-600 text-white'
                  : 'bg-slate-100 text-slate-700'
              }`}
            >
              {status.mic_rms}
            </span>
          </div>

          <div className="sharp-card flex items-center justify-between rounded-2xl px-4 py-3">
            <div>
              <p className="font-mono-tech text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Active Class
              </p>
              <p className="mt-0.5 flex items-center gap-1.5 text-sm font-extrabold text-slate-950">
                <GraduationCap className="h-4 w-4 text-violet-600" />
                <span>
                  {status.active_standard === 'All'
                    ? 'All (Std 1–12)'
                    : `Standard ${status.active_standard}`}
                </span>
              </p>
            </div>
            <span className="font-mono-tech rounded-lg bg-violet-600 px-2.5 py-1 text-xs font-bold uppercase text-white">
              {status.last_language}
            </span>
          </div>

          <div className="sharp-card flex items-center justify-between rounded-2xl px-4 py-3">
            <div>
              <p className="font-mono-tech text-[10px] font-bold uppercase tracking-wider text-slate-500">
                RAG Knowledge
              </p>
              <p className="mt-0.5 flex items-center gap-1.5 text-sm font-extrabold text-slate-950">
                <BookOpen className="h-4 w-4 text-emerald-600" />
                <span>{documents.length} Docs</span>
              </p>
            </div>
            <span className="font-mono-tech rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-bold text-white">
              {totalChunks} chunks
            </span>
          </div>
        </section>

        {/* Responsive Tab Bar (Phones & Tablets < 1024px) */}
        <nav className="grid grid-cols-3 gap-2 rounded-2xl border-2 border-slate-200 bg-white p-1.5 lg:hidden">
          <button
            type="button"
            onClick={() => setActiveTab('controls')}
            className={`font-mono-tech flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-bold uppercase tracking-wider transition ${
              activeTab === 'controls'
                ? 'bg-blue-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Radio className="h-3.5 w-3.5" /> Robot
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('rag')}
            className={`font-mono-tech flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-bold uppercase tracking-wider transition ${
              activeTab === 'rag'
                ? 'bg-blue-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <BookOpen className="h-3.5 w-3.5" /> RAG ({documents.length})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('logs')}
            className={`font-mono-tech flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-bold uppercase tracking-wider transition ${
              activeTab === 'logs'
                ? 'bg-blue-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <MessageSquareText className="h-3.5 w-3.5" /> Feed ({logs.length})
          </button>
        </nav>

        {/* Balanced 3-Column Desktop Grid / 2-Column Tablet Grid / Tabbed Mobile */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 lg:items-start">
          <div
            className={`lg:col-span-5 xl:col-span-4 ${
              activeTab === 'controls' ? 'block' : 'hidden lg:block'
            }`}
          >
            <RobotControlPanel status={status} onNotify={notify} />
          </div>

          <div
            className={`lg:col-span-7 xl:col-span-4 ${
              activeTab === 'rag' ? 'block' : 'hidden lg:block'
            }`}
          >
            <RagManagerPanel
              documents={documents}
              activeStandard={status.active_standard}
              robotConnected={status.connected}
              onDocumentsChanged={loadInitialData}
              onNotify={notify}
            />
          </div>

          <div
            className={`lg:col-span-12 xl:col-span-4 ${
              activeTab === 'logs' ? 'block' : 'hidden lg:block'
            }`}
          >
            <ActivityLogPanel logs={logs} />
          </div>
        </div>
      </main>
    </div>
  )
}
