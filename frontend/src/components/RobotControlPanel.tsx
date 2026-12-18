import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bot,
  Hand,
  Mic,
  MicOff,
  Radio,
  Send,
  Square,
  Volume2,
} from 'lucide-react'
import { sendRobotCommand } from '../api'
import type { LanguageCode, RobotStatus } from '../types'

interface Props {
  status: RobotStatus
  onNotify: (msg: string, isError?: boolean) => void
}

const STANDARDS = ['All', ...Array.from({ length: 12 }, (_, i) => String(i + 1))]

const STATE_META: Record<
  string,
  { badge: string; ring: string; orb: string; label: string }
> = {
  offline: {
    badge: 'bg-slate-200 text-slate-800',
    ring: 'border-slate-300',
    orb: 'bg-slate-900 text-slate-300',
    label: 'OFFLINE',
  },
  listening: {
    badge: 'bg-emerald-600 text-white',
    ring: 'border-emerald-600',
    orb: 'bg-emerald-600 text-white',
    label: 'LISTENING',
  },
  thinking: {
    badge: 'bg-amber-500 text-slate-950',
    ring: 'border-amber-500',
    orb: 'bg-amber-500 text-slate-950',
    label: 'THINKING',
  },
  speaking: {
    badge: 'bg-blue-600 text-white',
    ring: 'border-blue-600',
    orb: 'bg-blue-600 text-white',
    label: 'SPEAKING',
  },
  moving: {
    badge: 'bg-cyan-600 text-white',
    ring: 'border-cyan-600',
    orb: 'bg-cyan-600 text-white',
    label: 'MOVING',
  },
  handshake: {
    badge: 'bg-violet-600 text-white',
    ring: 'border-violet-600',
    orb: 'bg-violet-600 text-white',
    label: 'HANDSHAKE',
  },
  muted: {
    badge: 'bg-red-600 text-white',
    ring: 'border-red-600',
    orb: 'bg-red-600 text-white',
    label: 'MUTED',
  },
}

const LANG_LABEL: Record<LanguageCode, string> = {
  en: 'English (EN)',
  hi: 'हिंदी (HI)',
  mr: 'मराठी (MR)',
}

const EQ_BARS = [0.35, 0.55, 0.85, 1, 0.72, 0.92, 0.65, 0.95, 0.5, 0.78, 0.45, 0.6]

export function RobotControlPanel({ status, onNotify }: Props) {
  const [speakText, setSpeakText] = useState('')
  const [speakLang, setSpeakLang] = useState<LanguageCode>('en')
  const [busy, setBusy] = useState(false)
  const [activeCmd, setActiveCmd] = useState<string | null>(null)

  const runCmd = useCallback(
    async (payload: Parameters<typeof sendRobotCommand>[0], label: string) => {
      setBusy(true)
      setActiveCmd(payload.command)
      try {
        await sendRobotCommand(payload)
        onNotify(label)
      } catch (err) {
        onNotify((err as Error).message, true)
      } finally {
        setBusy(false)
        window.setTimeout(() => setActiveCmd(null), 450)
      }
    },
    [onNotify],
  )

  // Keyboard shortcuts for quick classroom drive control (when not typing in inputs)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!status.connected || busy) return
      const tag = (e.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return

      if (e.key === 'ArrowUp') {
        e.preventDefault()
        runCmd({ command: 'move_forward' }, 'Shortcut: Move Forward')
      } else if (e.key === 'ArrowDown') {
        e.preventDefault()
        runCmd({ command: 'move_backward' }, 'Shortcut: Move Backward')
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault()
        runCmd({ command: 'turn_left' }, 'Shortcut: Turn Left')
      } else if (e.key === 'ArrowRight') {
        e.preventDefault()
        runCmd({ command: 'turn_right' }, 'Shortcut: Turn Right')
      } else if (e.key === ' ') {
        e.preventDefault()
        runCmd({ command: 'stop' }, 'Shortcut: Emergency Stop')
      } else if (e.key.toLowerCase() === 'h') {
        runCmd({ command: 'handshake' }, 'Shortcut: Handshake')
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [status.connected, busy, runCmd])

  const rmsPct = Math.min(100, Math.round((status.mic_rms / 2500) * 100))
  const voiceHot = status.mic_rms >= 550 && !status.muted
  const meta = STATE_META[status.state] || STATE_META.offline

  return (
    <div className="space-y-4">
      {/* Hardware Telemetry Core */}
      <div className="sharp-card-accent rounded-2xl p-4 sm:p-5">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <Radio
              className={`h-5 w-5 shrink-0 ${
                status.connected ? 'text-blue-600 animate-pulse' : 'text-slate-400'
              }`}
            />
            <div className="min-w-0">
              <h2 className="font-display text-sm font-extrabold tracking-wide text-slate-950">
                AI TEACHER CORE
              </h2>
              <p className="truncate text-[11px] font-semibold text-slate-600">
                {status.robot_ip ? `Pico W • ${status.robot_ip}` : 'Waiting for Pico W link'}
              </p>
            </div>
          </div>
          <span
            className={`font-mono-tech shrink-0 rounded-md px-2.5 py-1 text-[11px] font-bold tracking-widest ${meta.badge}`}
          >
            {meta.label}
          </span>
        </div>

        {/* Core Reactor + Language + Acoustic Feed */}
        <div className="mt-4 flex items-center gap-4 rounded-xl border-2 border-slate-200 bg-slate-50 p-3.5">
          <div className="relative flex h-16 w-16 shrink-0 items-center justify-center">
            <div
              className={`absolute inset-0 rounded-full border-2 border-dashed ${meta.ring} ${
                status.connected ? 'animate-spin-slow' : ''
              }`}
            />
            <div
              className={`absolute inset-1.5 rounded-full border-2 border-violet-600/50 ${
                status.state === 'thinking' || status.state === 'speaking'
                  ? 'animate-spin-reverse'
                  : ''
              }`}
            />
            <div
              className={`relative flex h-10 w-10 items-center justify-center rounded-full shadow-md transition-colors ${meta.orb}`}
            >
              <Bot className="h-5 w-5" />
            </div>
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between text-xs">
              <span className="font-mono-tech flex items-center gap-1 font-bold text-slate-700">
                <Activity className="h-3.5 w-3.5 text-blue-600" />
                MIC LEVEL
              </span>
              <span
                className={`font-mono-tech text-[11px] font-bold ${
                  voiceHot ? 'text-emerald-700' : 'text-blue-700'
                }`}
              >
                {status.mic_rms} RMS
              </span>
            </div>
            <div className="mt-2 flex h-6 items-end gap-1">
              {EQ_BARS.map((weight, idx) => {
                const activeHeight = status.muted
                  ? 12
                  : Math.max(14, Math.min(100, Math.round(rmsPct * weight * 1.2)))
                return (
                  <div
                    key={idx}
                    className="flex h-full flex-1 items-end rounded-sm bg-slate-200 p-[1px]"
                  >
                    <div
                      className={`w-full rounded-sm transition-all duration-150 ${
                        status.muted
                          ? 'bg-red-600'
                          : voiceHot
                            ? 'bg-emerald-600'
                            : 'bg-blue-600'
                      }`}
                      style={{ height: `${activeHeight}%` }}
                    />
                  </div>
                )
              })}
            </div>
            <div className="font-mono-tech mt-1.5 flex items-center justify-between text-[10px] font-semibold text-slate-500">
              <span>VOICE: {LANG_LABEL[status.last_language] || 'English (EN)'}</span>
              <span>STD: {status.active_standard}</span>
            </div>
          </div>
        </div>

        {/* Standard Selector + Mute Button */}
        <div className="mt-3.5 flex flex-wrap items-end gap-2.5">
          <div className="flex-1 min-w-[140px]">
            <label className="font-mono-tech mb-1 block text-[10px] font-bold uppercase tracking-wider text-slate-600">
              Curriculum Standard
            </label>
            <select
              value={status.active_standard}
              onChange={(e) =>
                runCmd(
                  { command: 'set_standard', standard: e.target.value },
                  `Active curriculum set to Standard ${e.target.value}`,
                )
              }
              className="w-full rounded-xl border-2 border-slate-300 bg-white px-3 py-2 text-sm font-bold text-slate-900 focus:border-blue-600 focus:outline-none"
            >
              {STANDARDS.map((s) => (
                <option key={s} value={s}>
                  {s === 'All' ? 'All Standards (1–12)' : `Standard ${s}`}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={() =>
              runCmd(
                { command: 'set_mute', muted: !status.muted },
                status.muted ? 'Microphone unmuted' : 'Microphone muted',
              )
            }
            className={`font-mono-tech inline-flex items-center gap-1.5 rounded-xl border-2 px-3.5 py-2 text-xs font-bold uppercase tracking-wider transition ${
              status.muted
                ? 'border-red-700 bg-red-600 text-white hover:bg-red-700'
                : 'border-slate-900 bg-slate-950 text-white hover:bg-slate-800'
            }`}
          >
            {status.muted ? (
              <>
                <MicOff className="h-4 w-4" /> Unmute
              </>
            ) : (
              <>
                <Mic className="h-4 w-4" /> Mute Mic
              </>
            )}
          </button>
        </div>
      </div>

      {/* Actuator Control Matrix */}
      <div className="sharp-card rounded-2xl p-4 sm:p-5">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="font-display text-xs font-extrabold uppercase tracking-wider text-slate-950">
            Actuator Matrix
          </h3>
          <span className="font-mono-tech text-[10px] font-bold text-slate-500">
            KEYS: ARROWS • SPACE=STOP • H=WAVE
          </span>
        </div>

        <div className="flex flex-col items-center gap-2">
          <button
            type="button"
            disabled={!status.connected || busy}
            onClick={() =>
              runCmd({ command: 'move_forward' }, 'Commanded: Move Forward')
            }
            className={`font-mono-tech inline-flex h-10 w-36 items-center justify-center gap-1.5 rounded-xl bg-blue-600 text-xs font-bold uppercase tracking-wider text-white transition hover:bg-blue-700 active:scale-95 disabled:opacity-40 ${
              activeCmd === 'move_forward' ? 'ring-4 ring-blue-300' : ''
            }`}
          >
            <ArrowUp className="h-4 w-4" /> Forward
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={!status.connected || busy}
              onClick={() =>
                runCmd({ command: 'turn_left' }, 'Commanded: Turn Left')
              }
              className={`font-mono-tech inline-flex h-10 w-24 items-center justify-center gap-1 rounded-xl border-2 border-slate-300 bg-white text-xs font-bold uppercase tracking-wider text-slate-900 transition hover:border-blue-600 hover:bg-blue-50 hover:text-blue-700 active:scale-95 disabled:opacity-40 ${
                activeCmd === 'turn_left' ? 'ring-4 ring-blue-200 border-blue-600' : ''
              }`}
            >
              <ArrowLeft className="h-4 w-4" /> Left
            </button>
            <button
              type="button"
              disabled={!status.connected || busy}
              onClick={() => runCmd({ command: 'stop' }, 'Emergency Stop sent')}
              className={`font-mono-tech inline-flex h-10 w-24 items-center justify-center gap-1 rounded-xl bg-red-600 text-xs font-bold uppercase tracking-wider text-white transition hover:bg-red-700 active:scale-95 disabled:opacity-40 ${
                activeCmd === 'stop' ? 'ring-4 ring-red-300' : ''
              }`}
            >
              <Square className="h-4 w-4" /> Stop
            </button>
            <button
              type="button"
              disabled={!status.connected || busy}
              onClick={() =>
                runCmd({ command: 'turn_right' }, 'Commanded: Turn Right')
              }
              className={`font-mono-tech inline-flex h-10 w-24 items-center justify-center gap-1 rounded-xl border-2 border-slate-300 bg-white text-xs font-bold uppercase tracking-wider text-slate-900 transition hover:border-blue-600 hover:bg-blue-50 hover:text-blue-700 active:scale-95 disabled:opacity-40 ${
                activeCmd === 'turn_right' ? 'ring-4 ring-blue-200 border-blue-600' : ''
              }`}
            >
              Right <ArrowRight className="h-4 w-4" />
            </button>
          </div>

          <button
            type="button"
            disabled={!status.connected || busy}
            onClick={() =>
              runCmd({ command: 'move_backward' }, 'Commanded: Move Backward')
            }
            className={`font-mono-tech inline-flex h-10 w-36 items-center justify-center gap-1.5 rounded-xl border-2 border-slate-300 bg-white text-xs font-bold uppercase tracking-wider text-slate-900 transition hover:border-blue-600 hover:bg-blue-50 hover:text-blue-700 active:scale-95 disabled:opacity-40 ${
              activeCmd === 'move_backward' ? 'ring-4 ring-blue-200 border-blue-600' : ''
            }`}
          >
            <ArrowDown className="h-4 w-4" /> Backward
          </button>
        </div>

        <button
          type="button"
          disabled={!status.connected || busy}
          onClick={() =>
            runCmd({ command: 'handshake' }, 'Handshake gesture triggered')
          }
          className={`font-mono-tech mt-3.5 flex w-full items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-white transition hover:bg-violet-700 active:scale-[0.99] disabled:opacity-40 ${
            activeCmd === 'handshake' ? 'ring-4 ring-violet-300' : ''
          }`}
        >
          <Hand className="h-4 w-4" /> Trigger Handshake Protocol
        </button>
      </div>

      {/* Live Voice Broadcast */}
      <div className="sharp-card rounded-2xl p-4 sm:p-5">
        <div className="mb-2.5 flex items-center gap-2">
          <Volume2 className="h-4 w-4 text-blue-600" />
          <h3 className="font-display text-xs font-extrabold uppercase tracking-wider text-slate-950">
            Voice Broadcast
          </h3>
        </div>
        <div className="space-y-2.5">
          <select
            value={speakLang}
            onChange={(e) => setSpeakLang(e.target.value as LanguageCode)}
            className="w-full rounded-xl border-2 border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:outline-none"
          >
            <option value="en">English (Female Neural Voice)</option>
            <option value="hi">हिंदी (Female Neural Voice)</option>
            <option value="mr">मराठी (Female Neural Voice)</option>
          </select>
          <div className="flex gap-2">
            <input
              type="text"
              value={speakText}
              onChange={(e) => setSpeakText(e.target.value)}
              placeholder="Type message to speak..."
              className="flex-1 min-w-0 rounded-xl border-2 border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-950 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
            />
            <button
              type="button"
              disabled={!status.connected || !speakText.trim() || busy}
              onClick={async () => {
                await runCmd(
                  { command: 'speak', text: speakText, language: speakLang },
                  'Sent speech broadcast to AI Teacher',
                )
                setSpeakText('')
              }}
              className="font-mono-tech inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold uppercase tracking-wider text-white transition hover:bg-emerald-700 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" /> Speak
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
