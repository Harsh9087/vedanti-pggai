export type LanguageCode = 'en' | 'hi' | 'mr'

export type RobotStateType =
  | 'offline'
  | 'listening'
  | 'thinking'
  | 'speaking'
  | 'moving'
  | 'handshake'
  | 'muted'

export interface RobotStatus {
  connected: boolean
  state: RobotStateType
  muted: boolean
  active_standard: string
  last_language: LanguageCode
  mic_rms: number
  robot_ip: string | null
  uptime_sec: number
}

export interface DocumentMetadata {
  id: string
  filename: string
  standard: string
  subject: string
  language: string
  chunk_count: number
  file_size_bytes: number
  uploaded_at: string
}

export interface InteractionLog {
  id: number
  created_at: string
  source: string
  language: LanguageCode | string
  intent: string
  action: string
  transcript: string
  reply: string
  sources: string[]
  latency_ms: number
}

export interface RagQueryResponse {
  language: LanguageCode
  intent: string
  action: string
  reply: string
  sources: string[]
  latency_ms: number
}
