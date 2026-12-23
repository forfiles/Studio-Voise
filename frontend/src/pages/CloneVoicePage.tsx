import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  CheckCircle2,
  FileAudio,
  Info,
  Mic,
  ShieldCheck,
  Sparkles,
  Upload,
} from 'lucide-react'
import {
  apiFetch,
  formatBytes,
  formatDuration,
  Job,
  QualityReport,
  SystemInfo,
  VoiceModel,
} from '../api/client'
import { JobProgress } from '../components/JobProgress'
import { Alert, Badge, Button, Card, Input, Select, Textarea } from '../components/UI'
import { VoiceRecorder } from '../components/VoiceRecorder'
import { WaveformPlayer } from '../components/WaveformPlayer'
import { useI18n } from '../contexts/I18nContext'

interface AnalysisResult {
  filename: string
  metadata: { duration_sec: number; sample_rate: number; channels: number; format: string; file_size_bytes: number }
  quality: QualityReport
}

export function CloneVoicePage() {
  const { t } = useI18n()
  const navigate = useNavigate()
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const [tab, setTab] = useState<'upload' | 'record'>('upload')
  const [dragging, setDragging] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)

  const [analyzing, setAnalyzing] = useState(false)
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null)

  const [voiceName, setVoiceName] = useState('')
  const [description, setDescription] = useState('')
  const [language, setLanguage] = useState('auto')
  const [refText, setRefText] = useState('')
  const [engineId, setEngineId] = useState('silma-tts')
  const [consentAccepted, setConsentAccepted] = useState(false)
  const [systemInfo, setSystemInfo] = useState<SystemInfo | null>(null)

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [activeJob, setActiveJob] = useState<Job | null>(null)
  const [createdVoice, setCreatedVoice] = useState<VoiceModel | null>(null)

  useEffect(() => {
    apiFetch<SystemInfo>('/api/system/engines')
      .then((info) => {
        setSystemInfo(info)
        setEngineId(info.default_engine)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl)
    }
  }, [previewUrl])

  // Poll active cloning job
  useEffect(() => {
    if (!activeJob || activeJob.status === 'completed' || activeJob.status === 'failed') return
    const id = window.setInterval(async () => {
      try {
        const j = await apiFetch<Job>(`/api/jobs/${activeJob.id}`)
        setActiveJob(j)
        if (j.status === 'completed' && j.entity_id) {
          const v = await apiFetch<VoiceModel>(`/api/voices/${j.entity_id}`)
          setCreatedVoice(v)
        }
      } catch {
        // ignore transient poll errors
      }
    }, 800)
    return () => window.clearInterval(id)
  }, [activeJob?.id, activeJob?.status])

  const handleFileSelected = async (f: File) => {
    setError(null)
    setCreatedVoice(null)
    setActiveJob(null)

    const validExt = /\.(mp3|wav|m4a|flac|webm|ogg)$/i.test(f.name)
    if (!validExt) {
      setError('Unsupported format. Please upload MP3, WAV, M4A, or FLAC.')
      return
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    setFile(f)
    setPreviewUrl(URL.createObjectURL(f))
    if (!voiceName) {
      setVoiceName(f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').slice(0, 60))
    }

    // Run real backend quality analysis
    setAnalyzing(true)
    setAnalysis(null)
    try {
      const fd = new FormData()
      fd.append('file', f)
      const res = await apiFetch<AnalysisResult>('/api/voices/analyze', { method: 'POST', body: fd })
      setAnalysis(res)
    } catch (err: any) {
      setError(err?.message || 'Could not analyze audio quality.')
    } finally {
      setAnalyzing(false)
    }
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer.files?.[0]
    if (f) handleFileSelected(f)
  }

  const handleCreateVoice = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file) {
      setError('Please upload or record a voice sample first.')
      return
    }
    if (!voiceName.trim()) {
      setError('Please enter a name for your voice model.')
      return
    }
    if (!consentAccepted) {
      setError('Please accept the explicit consent & authorization attestation.')
      return
    }

    setError(null)
    setSubmitting(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('name', voiceName.trim())
      fd.append('description', description.trim())
      fd.append('language', language)
      fd.append('reference_text', refText.trim())
      fd.append('engine_id', engineId)
      fd.append('consent_accepted', 'true')

      const res = await apiFetch<{ voice: VoiceModel; job: Job }>('/api/voices/clone', {
        method: 'POST',
        body: fd,
      })
      setActiveJob(res.job)
    } catch (err: any) {
      setError(err?.message || t.common.error)
    } finally {
      setSubmitting(false)
    }
  }

  const resetAll = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    setFile(null)
    setPreviewUrl(null)
    setAnalysis(null)
    setVoiceName('')
    setDescription('')
    setRefText('')
    setConsentAccepted(false)
    setActiveJob(null)
    setCreatedVoice(null)
    setError(null)
  }

  const cloningEngines = systemInfo?.engines.filter((e) => e.supports_voice_cloning) || []

  return (
    <div className="space-y-6 vf-fade-in">
      <div>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight">{t.clone.title}</h1>
        <p className="mt-1 text-sm text-neutral-500">{t.clone.subtitle}</p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Active job / success view */}
      {activeJob && (
        <div className="space-y-4">
          <JobProgress
            job={activeJob}
            title={activeJob.status === 'completed' ? t.clone.successTitle : t.clone.processingTitle}
          />
          {createdVoice && activeJob.status === 'completed' && (
            <Card className="p-6 space-y-4 vf-fade-in">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-black text-white">
                    <CheckCircle2 className="h-5 w-5" />
                  </div>
                  <div>
                    <h3 className="text-lg font-semibold">{createdVoice.name}</h3>
                    <div className="text-xs text-neutral-500">
                      {createdVoice.language.toUpperCase()} · {formatDuration(createdVoice.duration_sec)} · {t.library.quality}: {Math.round(createdVoice.quality_score)}/100
                    </div>
                  </div>
                </div>
                <Badge variant="solid">Ready</Badge>
              </div>

              {createdVoice.reference_text && (
                <div className="rounded-xl border border-neutral-200 bg-neutral-50 p-3.5 text-xs">
                  <div className="font-semibold text-neutral-700 mb-1">
                    Reference transcript ({createdVoice.reference_text_source}):
                  </div>
                  <p className="text-neutral-600">{createdVoice.reference_text}</p>
                </div>
              )}

              <div className="flex flex-wrap gap-3">
                <Button onClick={() => navigate(`/studio?voice=${createdVoice.id}`)}>
                  <Sparkles className="h-4 w-4" />
                  {t.clone.useInStudio}
                </Button>
                <Button variant="secondary" onClick={() => navigate('/library')}>
                  {t.clone.goLibrary}
                </Button>
                <Button variant="ghost" onClick={resetAll}>
                  {t.clone.cloneAnother}
                </Button>
              </div>
            </Card>
          )}
        </div>
      )}

      {!activeJob && (
        <div className="grid lg:grid-cols-3 gap-6 items-start">
          {/* Left 2 columns: Upload / Record + Form */}
          <form onSubmit={handleCreateVoice} className="lg:col-span-2 space-y-6">
            <Card className="p-6 space-y-5">
              {/* Upload vs Record toggle */}
              <div className="inline-flex rounded-xl border border-neutral-200 bg-neutral-50 p-1">
                <button
                  type="button"
                  onClick={() => setTab('upload')}
                  className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors cursor-pointer ${
                    tab === 'upload' ? 'bg-black text-white' : 'text-neutral-600 hover:text-black'
                  }`}
                >
                  <Upload className="h-3.5 w-3.5" />
                  {t.clone.uploadTab}
                </button>
                <button
                  type="button"
                  onClick={() => setTab('record')}
                  className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors cursor-pointer ${
                    tab === 'record' ? 'bg-black text-white' : 'text-neutral-600 hover:text-black'
                  }`}
                >
                  <Mic className="h-3.5 w-3.5" />
                  {t.clone.recordTab}
                </button>
              </div>

              <input
                ref={fileInputRef}
                type="file"
                accept=".mp3,.wav,.m4a,.flac,audio/mpeg,audio/wav,audio/mp4,audio/flac"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) handleFileSelected(f)
                }}
              />

              {tab === 'upload' && !file && (
                <div
                  onDragOver={(e) => {
                    e.preventDefault()
                    setDragging(true)
                  }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  className={`rounded-2xl border-2 border-dashed p-10 text-center transition-colors cursor-pointer ${
                    dragging ? 'border-black bg-neutral-50' : 'border-neutral-200 hover:border-neutral-400 bg-white'
                  }`}
                >
                  <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-neutral-100 text-black">
                    <FileAudio className="h-6 w-6" />
                  </div>
                  <p className="text-sm font-medium text-black">{t.clone.dropHint}</p>
                  <p className="mt-1 text-xs text-neutral-500">{t.clone.formatsHint}</p>
                  <div className="mt-5">
                    <Button
                      type="button"
                      size="lg"
                      onClick={(e) => {
                        e.stopPropagation()
                        fileInputRef.current?.click()
                      }}
                    >
                      <Upload className="h-4 w-4" />
                      {t.clone.uploadYourVoice}
                    </Button>
                  </div>
                </div>
              )}

              {tab === 'record' && !file && <VoiceRecorder onRecorded={handleFileSelected} />}

              {/* Uploaded file preview & metadata */}
              {file && (
                <div className="space-y-4">
                  <WaveformPlayer
                    src={previewUrl}
                    title={file.name}
                    subtitle={`${formatBytes(file.size)} · ${(analysis?.metadata.format || file.name.split('.').pop() || '').toUpperCase()}`}
                    durationHint={analysis?.metadata.duration_sec}
                  />

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="rounded-xl border border-neutral-200 p-3">
                      <div className="text-[11px] text-neutral-500">{t.clone.duration}</div>
                      <div className="text-sm font-semibold mt-0.5 font-mono">
                        {analysis ? formatDuration(analysis.metadata.duration_sec) : '—'}
                      </div>
                    </div>
                    <div className="rounded-xl border border-neutral-200 p-3">
                      <div className="text-[11px] text-neutral-500">{t.clone.size}</div>
                      <div className="text-sm font-semibold mt-0.5 font-mono">{formatBytes(file.size)}</div>
                    </div>
                    <div className="rounded-xl border border-neutral-200 p-3">
                      <div className="text-[11px] text-neutral-500">{t.clone.format}</div>
                      <div className="text-sm font-semibold mt-0.5 uppercase">
                        {analysis?.metadata.format || file.name.split('.').pop()}
                      </div>
                    </div>
                    <div className="rounded-xl border border-neutral-200 p-3">
                      <div className="text-[11px] text-neutral-500">{t.clone.sampleRate}</div>
                      <div className="text-sm font-semibold mt-0.5 font-mono">
                        {analysis?.metadata.sample_rate ? `${(analysis.metadata.sample_rate / 1000).toFixed(1)} kHz` : '—'}
                      </div>
                    </div>
                  </div>

                  {/* Quality diagnostics */}
                  {analyzing && (
                    <div className="rounded-xl border border-neutral-200 bg-neutral-50 p-4 text-xs text-neutral-600">
                      {t.clone.analyzing}
                    </div>
                  )}

                  {analysis?.quality && (
                    <div className="rounded-xl border border-neutral-200 bg-neutral-50 p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 text-sm font-semibold">
                          {analysis.quality.can_clone ? (
                            <CheckCircle2 className="h-4 w-4 text-black" />
                          ) : (
                            <AlertTriangle className="h-4 w-4 text-black" />
                          )}
                          {t.clone.qualityTitle}
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge variant={analysis.quality.has_background_noise ? 'outline' : 'neutral'}>
                            {analysis.quality.has_background_noise ? t.clone.noiseDetected : t.clone.cleanAudio}
                          </Badge>
                          <Badge variant="solid">
                            {Math.round(analysis.quality.score)}/100 · {analysis.quality.grade}
                          </Badge>
                        </div>
                      </div>

                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                        <div>
                          <span className="text-neutral-500">{t.clone.snr}: </span>
                          <span className="font-mono font-medium">{analysis.quality.snr_db} dB</span>
                        </div>
                        <div>
                          <span className="text-neutral-500">{t.clone.noiseFloor}: </span>
                          <span className="font-mono font-medium">{analysis.quality.noise_floor_dbfs} dBFS</span>
                        </div>
                        <div>
                          <span className="text-neutral-500">{t.clone.clipping}: </span>
                          <span className="font-mono font-medium">{analysis.quality.clipping_pct}%</span>
                        </div>
                        <div>
                          <span className="text-neutral-500">{t.clone.silence}: </span>
                          <span className="font-mono font-medium">{analysis.quality.silence_pct}%</span>
                        </div>
                      </div>

                      {analysis.quality.issues?.length > 0 && (
                        <ul className="space-y-1 text-xs text-neutral-800 border-t border-neutral-200 pt-2.5">
                          {analysis.quality.issues.map((iss, i) => (
                            <li key={i} className="flex items-start gap-2">
                              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                              <span>{iss}</span>
                            </li>
                          ))}
                        </ul>
                      )}

                      {analysis.quality.recommendations?.length > 0 && (
                        <ul className="space-y-1 text-xs text-neutral-600">
                          {analysis.quality.recommendations.map((rec, i) => (
                            <li key={i} className="flex items-start gap-2">
                              <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                              <span>{rec}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      if (previewUrl) URL.revokeObjectURL(previewUrl)
                      setFile(null)
                      setPreviewUrl(null)
                      setAnalysis(null)
                    }}
                  >
                    {t.clone.replaceFile}
                  </Button>
                </div>
              )}
            </Card>

            {/* Voice Metadata & Consent */}
            <Card className="p-6 space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-neutral-700">{t.clone.voiceName} *</label>
                  <Input
                    required
                    value={voiceName}
                    onChange={(e) => setVoiceName(e.target.value)}
                    placeholder={t.clone.voiceNamePlaceholder}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-neutral-700">{t.clone.language}</label>
                  <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
                    <option value="auto">{t.clone.langAuto}</option>
                    <option value="en">{t.clone.langEn}</option>
                    <option value="ar">{t.clone.langAr}</option>
                  </Select>
                </div>
              </div>

              {cloningEngines.length > 0 && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-neutral-700">{t.clone.engineLabel}</label>
                  <Select value={engineId} onChange={(e) => setEngineId(e.target.value)}>
                    {cloningEngines.map((eng) => (
                      <option key={eng.id} value={eng.id} disabled={!eng.available}>
                        {eng.name} — {eng.license} {eng.available ? '' : '(not installed)'}
                      </option>
                    ))}
                  </Select>
                </div>
              )}

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-neutral-700">{t.clone.refText}</label>
                <Textarea
                  rows={2}
                  value={refText}
                  onChange={(e) => setRefText(e.target.value)}
                  placeholder={t.clone.refTextPlaceholder}
                />
                <p className="text-[11px] text-neutral-500">{t.clone.refTextHint}</p>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-neutral-700">{t.clone.description}</label>
                <Input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional notes..." />
              </div>

              {/* Mandatory explicit consent */}
              <div className="rounded-xl border border-neutral-300 bg-neutral-50 p-4 space-y-2.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-black">
                  <ShieldCheck className="h-4 w-4" />
                  {t.clone.consentTitle}
                </div>
                <label className="flex items-start gap-3 text-xs text-neutral-700 cursor-pointer leading-relaxed">
                  <input
                    type="checkbox"
                    checked={consentAccepted}
                    onChange={(e) => setConsentAccepted(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-neutral-400 accent-black shrink-0"
                  />
                  <span>{t.clone.consentCheck}</span>
                </label>
              </div>

              <Button
                type="submit"
                size="lg"
                loading={submitting}
                disabled={!file || !consentAccepted || (analysis ? !analysis.quality.can_clone : false)}
                className="w-full"
              >
                <Sparkles className="h-4 w-4" />
                {t.clone.createMyVoice}
              </Button>
            </Card>
          </form>

          {/* Right column: Recording Guidelines */}
          <Card className="p-6 space-y-4">
            <h2 className="text-sm font-semibold">{t.clone.recommendations}</h2>
            <ul className="space-y-3">
              {t.clone.recTips.map((tip, i) => (
                <li key={i} className="flex items-start gap-3 text-xs text-neutral-600 leading-relaxed">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-black text-white text-[10px] font-semibold">
                    {i + 1}
                  </span>
                  <span>{tip}</span>
                </li>
              ))}
            </ul>
            <div className="border-t border-neutral-100 pt-4 text-[11px] text-neutral-500 leading-relaxed">
              All uploaded audio stays inside private, user-isolated local storage and is never sent to any external API. You can permanently delete your recordings at any time.
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}
