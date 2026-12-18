import type {
  DocumentMetadata,
  InteractionLog,
  LanguageCode,
  RagQueryResponse,
  RobotStatus,
} from './types'

const PIN_KEY = 'vedanti_dashboard_pin'

export function getSavedPin(): string {
  return localStorage.getItem(PIN_KEY) || ''
}

export function savePin(pin: string): void {
  localStorage.setItem(PIN_KEY, pin)
}

export function clearPin(): void {
  localStorage.removeItem(PIN_KEY)
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  pinOverride?: string,
): Promise<T> {
  const pin = pinOverride ?? getSavedPin()
  const headers = new Headers(options.headers)
  if (pin) {
    headers.set('X-Dashboard-Pin', pin)
  }

  const res = await fetch(path, { ...options, headers })
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const err = await res.json()
      message = err.detail || message
    } catch {
      // keep fallback
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export async function verifyPin(pin: string): Promise<boolean> {
  await apiFetch('/api/auth/verify', { method: 'POST' }, pin)
  return true
}

export function fetchRobotStatus(): Promise<RobotStatus> {
  return apiFetch<RobotStatus>('/api/robot/status')
}

export function sendRobotCommand(payload: {
  command: string
  text?: string
  language?: LanguageCode
  standard?: string
  muted?: boolean
  duration_ms?: number
  speed?: number
}): Promise<Record<string, unknown>> {
  return apiFetch('/api/robot/command', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function fetchLogs(limit = 50): Promise<InteractionLog[]> {
  return apiFetch<InteractionLog[]>(`/api/logs?limit=${limit}`)
}

export function fetchDocuments(): Promise<DocumentMetadata[]> {
  return apiFetch<DocumentMetadata[]>('/api/documents')
}

export async function uploadDocument(params: {
  file: File
  standard: string
  subject: string
  language: string
}): Promise<DocumentMetadata> {
  const form = new FormData()
  form.append('file', params.file)
  form.append('standard', params.standard)
  form.append('subject', params.subject)
  form.append('language', params.language)

  return apiFetch<DocumentMetadata>('/api/documents/upload', {
    method: 'POST',
    body: form,
  })
}

export function addTextKnowledge(payload: {
  title: string
  content: string
  standard: string
  subject: string
  language: string
}): Promise<DocumentMetadata> {
  return apiFetch<DocumentMetadata>('/api/documents/text', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function deleteDocument(docId: string): Promise<{ deleted: boolean; id: string }> {
  return apiFetch(`/api/documents/${encodeURIComponent(docId)}`, {
    method: 'DELETE',
  })
}

export function queryRag(payload: {
  question: string
  standard?: string
  speak_on_robot?: boolean
}): Promise<RagQueryResponse> {
  return apiFetch<RagQueryResponse>('/api/rag/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function buildDashboardWsUrl(): string {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const pin = encodeURIComponent(getSavedPin())
  return `${proto}//${window.location.host}/ws/dashboard?pin=${pin}`
}
