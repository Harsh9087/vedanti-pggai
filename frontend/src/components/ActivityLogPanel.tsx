import { useMemo, useState } from 'react'
import { MessageSquareText, Search, Terminal } from 'lucide-react'
import type { InteractionLog } from '../types'

interface Props {
  logs: InteractionLog[]
}

const LANG_NAME: Record<string, string> = {
  en: 'English',
  hi: 'हिंदी',
  mr: 'मराठी',
}

export function ActivityLogPanel({ logs }: Props) {
  const [langFilter, setLangFilter] = useState<'all' | 'en' | 'hi' | 'mr'>('all')
  const [query, setQuery] = useState('')

  const filteredLogs = useMemo(() => {
    const q = query.trim().toLowerCase()
    return logs.filter((log) => {
      if (langFilter !== 'all' && log.language !== langFilter) return false
      if (!q) return true
      return (
        log.transcript.toLowerCase().includes(q) ||
        log.reply.toLowerCase().includes(q) ||
        log.intent.toLowerCase().includes(q)
      )
    })
  }, [logs, langFilter, query])

  return (
    <div className="sharp-card rounded-2xl p-4 sm:p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MessageSquareText className="h-5 w-5 text-blue-600" />
          <h2 className="font-display text-sm font-extrabold tracking-wide text-slate-950">
            LIVE CLASSROOM STREAM
          </h2>
        </div>
        <span className="font-mono-tech rounded-md bg-blue-600 px-2.5 py-0.5 text-[11px] font-bold text-white">
          {filteredLogs.length} EVENTS
        </span>
      </div>

      {/* Reactive Filter Bar */}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex rounded-xl border-2 border-slate-200 bg-slate-50 p-0.5">
          {(['all', 'en', 'hi', 'mr'] as const).map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => setLangFilter(code)}
              className={`font-mono-tech rounded-lg px-2.5 py-1 text-[11px] font-bold uppercase transition ${
                langFilter === code
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-600 hover:text-slate-950'
              }`}
            >
              {code === 'all' ? 'All' : LANG_NAME[code]}
            </button>
          ))}
        </div>

        <div className="relative flex-1 min-w-[140px]">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter Q&A..."
            className="w-full rounded-xl border-2 border-slate-200 bg-slate-50 py-1 pl-8 pr-2.5 text-xs font-medium text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
          />
        </div>
      </div>

      {filteredLogs.length === 0 ? (
        <div className="rounded-xl border-2 border-dashed border-slate-200 bg-slate-50 py-12 text-center text-xs font-medium text-slate-500">
          <Terminal className="mx-auto mb-2 h-5 w-5 text-slate-400" />
          {logs.length === 0
            ? 'No interactions recorded yet. Speak to the AI Teacher or run a sandbox query.'
            : 'No events match your current filter.'}
        </div>
      ) : (
        <div className="space-y-2.5 max-h-[640px] overflow-y-auto pr-1">
          {filteredLogs.map((log, idx) => (
            <div
              key={log.id}
              className={`rounded-xl border-2 p-3.5 text-sm transition ${
                idx === 0 && langFilter === 'all' && !query
                  ? 'border-blue-600 bg-blue-50/40'
                  : 'border-slate-200 bg-slate-50/80 hover:border-blue-600 hover:bg-white'
              }`}
            >
              <div className="font-mono-tech mb-1.5 flex flex-wrap items-center justify-between gap-1.5 text-[10px] text-slate-600">
                <div className="flex flex-wrap items-center gap-1">
                  {idx === 0 && langFilter === 'all' && !query && (
                    <span className="rounded bg-emerald-600 px-1.5 py-0.5 font-bold text-white">
                      LIVE
                    </span>
                  )}
                  <span className="rounded bg-blue-600 px-1.5 py-0.5 font-bold text-white">
                    {LANG_NAME[log.language] || log.language}
                  </span>
                  <span className="rounded bg-slate-900 px-1.5 py-0.5 font-bold text-white">
                    {log.intent}
                  </span>
                  {log.action !== 'none' && (
                    <span className="rounded bg-violet-600 px-1.5 py-0.5 font-bold text-white">
                      {log.action}
                    </span>
                  )}
                  <span className="font-semibold text-slate-500">[{log.source}]</span>
                </div>
                <span className="font-semibold">
                  {new Date(log.created_at).toLocaleTimeString()} • {log.latency_ms}ms
                </span>
              </div>

              <div className="text-xs text-slate-800">
                <span className="font-mono-tech font-bold uppercase text-slate-500">
                  Student:{' '}
                </span>
                {log.transcript}
              </div>
              <div className="mt-1 text-xs font-semibold text-slate-950">
                <span className="font-mono-tech font-bold uppercase text-blue-700">
                  AI Teacher:{' '}
                </span>
                {log.reply}
              </div>

              {log.sources.length > 0 && (
                <div className="font-mono-tech mt-1.5 text-[10px] font-bold text-emerald-700">
                  Sources: {log.sources.join(' | ')}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
