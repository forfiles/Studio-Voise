const TOKEN_KEY = 'voxforge_token'

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function apiFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken()
  const headers = new Headers(init.headers || {})
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const isForm = init.body instanceof FormData
  if (!isForm && init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const res = await fetch(path, { ...init, headers })
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const data = await res.json()
      msg = data.detail || data.message || msg
    } catch {
      // ignore
    }
    if (res.status === 401 && !path.includes('/auth/login') && !path.includes('/auth/register')) {
      window.dispatchEvent(new Event('voxforge:unauthorized'))
    }
    throw new ApiError(res.status, typeof msg === 'string' ? msg : JSON.stringify(msg))
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export async function fetchAudioBlobUrl(path: string): Promise<string> {
  const token = getStoredToken()
  const headers = new Headers()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const res = await fetch(path, { headers })
  if (!res.ok) throw new ApiError(res.status, 'Failed to load audio stream.')
  const blob = await res.blob()
  return URL.createObjectURL(blob)
}

export async function downloadProtectedFile(path: string, fallbackName: string) {
  const token = getStoredToken()
  const headers = new Headers()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const res = await fetch(path, { headers })
  if (!res.ok) throw new ApiError(res.status, 'Failed to download audio file.')
  const disp = res.headers.get('Content-Disposition') || ''
  const match = disp.match(/filename="?([^";]+)"?/i)
  const filename = match ? match[1] : fallbackName
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 5000)
}

// Shared types
export interface User {
  id: string
  email: string
  full_name: string
  preferred_language: 'en' | 'ar'
  is_active: boolean
  created_at: string
}

export interface QualityReport {
  score: number
  grade: 'excellent' | 'good' | 'fair' | 'poor'
  can_clone: boolean
  duration_sec: number
  active_speech_sec?: number
  sample_rate: number
  rms_dbfs: number
  peak_dbfs: number
  noise_floor_dbfs: number
  snr_db: number
  clipping_pct: number
  silence_pct: number
  spectral_flatness: number
  has_background_noise: boolean
  issues: string[]
  recommendations: string[]
}

export interface VoiceModel {
  id: string
  name: string
  description: string
  engine_id: string
  language: string
  status: 'pending' | 'processing' | 'ready' | 'failed'
  error_message?: string | null
  reference_text: string
  reference_text_source: string
  original_filename: string
  audio_format: string
  file_size_bytes: number
  duration_sec: number
  sample_rate: number
  channels: number
  quality_score: number
  quality_report: QualityReport | Record<string, any>
  voice_signature: Record<string, any>
  is_encrypted: boolean
  created_at: string
  updated_at: string
}

export interface AudioGeneration {
  id: string
  voice_id?: string | null
  voice_name_snapshot: string
  engine_id: string
  text: string
  language: string
  speed: number
  pitch_semitones: number
  stability: number
  emotion: string
  nfe_step: number
  export_format: 'mp3' | 'wav'
  duration_sec: number
  file_size_bytes: number
  character_count: number
  generation_time_sec: number
  status: 'pending' | 'processing' | 'ready' | 'failed'
  error_message?: string | null
  created_at: string
}

export interface Job {
  id: string
  job_type: string
  entity_id?: string | null
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  stage: string
  message: string
  result: Record<string, any>
  error_message?: string | null
  attempts: number
  created_at: string
  started_at?: string | null
  completed_at?: string | null
  updated_at: string
}

export interface EngineInfo {
  id: string
  name: string
  license: string
  commercial_allowed: boolean
  supports_voice_cloning: boolean
  languages: string[]
  min_ram_gb: number
  recommended_gpu: string
  description: string
  available: boolean
  installed: boolean
  loaded: boolean
  device: string
  model_size_mb?: number
  whisper_ready?: boolean
  status_message: string
}

export interface SystemInfo {
  default_engine: string
  hardware: {
    platform: string
    python_version: string
    cpu_count: number
    cuda_available: boolean
    gpu_name?: string | null
    torch_version?: string | null
    active_device: string
  }
  ffmpeg_available: boolean
  storage_encryption: boolean
  database_backend: string
  task_queue: string
  consent_statement: string
  max_upload_mb: number
  max_tts_chars: number
  engines: EngineInfo[]
}

export interface DashboardData {
  total_voices: number
  ready_voices: number
  total_generations: number
  total_characters: number
  total_audio_duration_sec: number
  storage_used_bytes: number
  active_engine: EngineInfo
  recent_voices: VoiceModel[]
  recent_generations: AudioGeneration[]
  recent_jobs: Job[]
}

export function formatBytes(bytes: number): string {
  if (!bytes) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.min(sizes.length - 1, Math.floor(Math.log(bytes) / Math.log(k)))
  return `${(bytes / Math.pow(k, i)).toFixed(i === 0 ? 0 : 1)} ${sizes[i]}`
}

export function formatDuration(sec: number): string {
  const s = Math.max(0, Math.round(sec || 0))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m}:${r.toString().padStart(2, '0')}`
}

export function formatDate(iso: string, lang: 'en' | 'ar' = 'en'): string {
  try {
    return new Intl.DateTimeFormat(lang === 'ar' ? 'ar-SA' : 'en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    }).format(new Date(iso))
  } catch {
    return iso.slice(0, 10)
  }
}
