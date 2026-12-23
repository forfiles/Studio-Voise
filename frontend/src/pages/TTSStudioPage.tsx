import React, { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Download, Play, RefreshCw, ShieldCheck, Volume2 } from 'lucide-react'
import {
  apiFetch,
  AudioGeneration,
  downloadProtectedFile,
  fetchAudioBlobUrl,
  formatDuration,
  Job,
  VoiceModel,
} from '../api/client'
import { JobProgress } from '../components/JobProgress'
import { Alert, Badge, Button, Card, Select, Textarea } from '../components/UI'
import { WaveformPlayer } from '../components/WaveformPlayer'
import { useI18n } from '../contexts/I18nContext'

export function TTSStudioPage() {
  const { t } = useI18n()
  const [params] = useSearchParams()

  const [voices, setVoices] = useState<VoiceModel[]>([])
  const [selectedVoiceId, setSelectedVoiceId] = useState('')
  const [text, setText] = useState('')
  const [language, setLanguage] = useState<'auto' | 'en' | 'ar'>('auto')
  const [speed, setSpeed] = useState(1.0)
  const [pitch, setPitch] = useState(0)
  const [stability, setStability] = useState(0.6)
  const [emotion, setEmotion] = useState('neutral')
  const [nfeStep, setNfeStep] = useState(16)
  const [exportFormat, setExportFormat] = useState<'mp3' | 'wav'>('mp3')

  const [voicePreviewUrl, setVoicePreviewUrl] = useState<string | null>(null)
  const [previewingVoice, setPreviewingVoice] = useState(false)

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [activeJob, setActiveJob] = useState<Job | null>(null)
  const [outputGen, setOutputGen] = useState<AudioGeneration | null>(null)
  const [outputAudioUrl, setOutputAudioUrl] = useState<string | null>(null)

  useEffect(() => {
    apiFetch<VoiceModel[]>('/api/voices')
      .then((list) => {
        const ready = list.filter((v) => v.status === 'ready')
        setVoices(ready)
        const requested = params.get('voice')
        if (requested && ready.some((v) => v.id === requested)) {
          setSelectedVoiceId(requested)
        } else if (ready.length > 0) {
          setSelectedVoiceId(ready[0].id)
        }
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    return () => {
      if (outputAudioUrl) URL.revokeObjectURL(outputAudioUrl)
      if (voicePreviewUrl) URL.revokeObjectURL(voicePreviewUrl)
    }
  }, [outputAudioUrl, voicePreviewUrl])

  // Poll synthesis job
  useEffect(() => {
    if (!activeJob || activeJob.status === 'completed' || activeJob.status === 'failed') return
    const id = window.setInterval(async () => {
      try {
        const j = await apiFetch<Job>(`/api/jobs/${activeJob.id}`)
        setActiveJob(j)
        if (j.status === 'completed' && j.entity_id) {
          const gen = await apiFetch<AudioGeneration>(`/api/tts/${j.entity_id}`)
          setOutputGen(gen)
          const blobUrl = await fetchAudioBlobUrl(`/api/tts/${gen.id}/audio?fmt=${gen.export_format}`)
          setOutputAudioUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev)
            return blobUrl
          })
        }
      } catch {
        // ignore transient errors
      }
    }, 800)
    return () => window.clearInterval(id)
  }, [activeJob?.id, activeJob?.status])

  const selectedVoice = voices.find((v) => v.id === selectedVoiceId)

  const handlePreviewVoice = async () => {
    if (!selectedVoiceId) return
    setPreviewingVoice(true)
    try {
      const url = await fetchAudioBlobUrl(`/api/voices/${selectedVoiceId}/preview`)
      setVoicePreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev)
        return url
      })
      const a = new Audio(url)
      await a.play()
    } catch (e: any) {
      setError(e?.message || 'Failed to preview voice.')
    } finally {
      setPreviewingVoice(false)
    }
  }

  const handleGenerate = async (seedOverride?: number) => {
    if (!selectedVoiceId) {
      setError('Please select a cloned voice first.')
      return
    }
    if (!text.trim()) {
      setError('Please enter text to convert to speech.')
      return
    }
    setError(null)
    setSubmitting(true)
    try {
      const res = await apiFetch<{ generation: AudioGeneration; job: Job }>('/api/tts/generate', {
        method: 'POST',
        body: JSON.stringify({
          voice_id: selectedVoiceId,
          text: text.trim(),
          language,
          speed,
          pitch_semitones: pitch,
          stability,
          emotion,
          nfe_step: nfeStep,
          export_format: exportFormat,
          seed: seedOverride ?? null,
        }),
      })
      setActiveJob(res.job)
    } catch (err: any) {
      setError(err?.message || t.common.error)
    } finally {
      setSubmitting(false)
    }
  }

  const isBusy = submitting || (activeJob !== null && (activeJob.status === 'queued' || activeJob.status === 'running'))
  const maxChars = 5000

  return (
    <div className="space-y-6 vf-fade-in">
      <div>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight">{t.studio.title}</h1>
        <p className="mt-1 text-sm text-neutral-500">{t.studio.subtitle}</p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {voices.length === 0 && (
        <Card className="p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-neutral-50">
          <div className="text-sm text-neutral-700">{t.studio.noVoiceWarning}</div>
          <Link to="/clone">
            <Button size="md">{t.studio.cloneFirst}</Button>
          </Link>
        </Card>
      )}

      <div className="grid lg:grid-cols-3 gap-6 items-start">
        {/* Main text editor & output */}
        <div className="lg:col-span-2 space-y-5">
          <Card className="p-6 space-y-4">
            <div className="flex items-center justify-between gap-3">
              <label className="text-xs font-semibold uppercase tracking-wide text-neutral-600">
                {t.studio.scriptLabel}
              </label>
              <span className={`text-xs font-mono ${text.length > maxChars * 0.9 ? 'text-black font-semibold' : 'text-neutral-500'}`}>
                {text.length.toLocaleString()} / {maxChars.toLocaleString()} {t.studio.chars}
              </span>
            </div>

            <Textarea
              rows={9}
              maxLength={maxChars}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={t.studio.scriptPlaceholder}
              dir="auto"
              className="text-base leading-relaxed min-h-[220px]"
            />

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="flex items-center gap-2 text-[11px] text-neutral-500">
                <ShieldCheck className="h-3.5 w-3.5 text-black shrink-0" />
                <span>{t.studio.selfHostedFooter}</span>
              </div>
              <Button
                size="lg"
                loading={isBusy}
                disabled={!selectedVoiceId || !text.trim()}
                onClick={() => handleGenerate()}
              >
                <Volume2 className="h-4 w-4" />
                {isBusy ? t.studio.generating : t.studio.generateBtn}
              </Button>
            </div>
          </Card>

          {/* Real-time progress */}
          {activeJob && (activeJob.status === 'queued' || activeJob.status === 'running' || activeJob.status === 'failed') && (
            <JobProgress job={activeJob} title={t.studio.generating} />
          )}

          {/* Output player */}
          <Card className="p-6 space-y-4">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-sm font-semibold">{t.studio.outputTitle}</h2>
              {outputGen && (
                <div className="flex items-center gap-2">
                  <Badge variant="neutral">{outputGen.language.toUpperCase()}</Badge>
                  <Badge variant="neutral">{formatDuration(outputGen.duration_sec)}</Badge>
                  <Badge variant="solid">{outputGen.export_format.toUpperCase()}</Badge>
                </div>
              )}
            </div>

            {outputGen && outputAudioUrl ? (
              <div className="space-y-4">
                <WaveformPlayer
                  src={outputAudioUrl}
                  title={outputGen.voice_name_snapshot}
                  subtitle={`${outputGen.emotion} · ${outputGen.speed.toFixed(2)}x · ${outputGen.generation_time_sec}s render`}
                  durationHint={outputGen.duration_sec}
                />
                <div className="flex flex-wrap gap-2.5">
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() =>
                      downloadProtectedFile(`/api/tts/${outputGen.id}/audio?fmt=mp3&download=true`, `voxforge_${outputGen.id.slice(0, 8)}.mp3`)
                    }
                  >
                    <Download className="h-3.5 w-3.5" />
                    {t.studio.downloadMp3}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() =>
                      downloadProtectedFile(`/api/tts/${outputGen.id}/audio?fmt=wav&download=true`, `voxforge_${outputGen.id.slice(0, 8)}.wav`)
                    }
                  >
                    <Download className="h-3.5 w-3.5" />
                    {t.studio.downloadWav}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={isBusy}
                    onClick={() => handleGenerate(Math.floor(Math.random() * 1000000))}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    {t.studio.regenerate}
                  </Button>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-neutral-200 py-10 text-center text-xs text-neutral-500">
                {t.studio.outputEmpty}
              </div>
            )}
          </Card>
        </div>

        {/* Right control panel */}
        <Card className="p-6 space-y-5">
          {/* Voice selector */}
          <div className="space-y-2">
            <label className="text-xs font-semibold text-neutral-700">{t.studio.selectVoice}</label>
            <Select value={selectedVoiceId} onChange={(e) => setSelectedVoiceId(e.target.value)} disabled={!voices.length}>
              {voices.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} ({v.language.toUpperCase()})
                </option>
              ))}
            </Select>
            {selectedVoice && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                loading={previewingVoice}
                onClick={handlePreviewVoice}
                className="w-full"
              >
                <Play className="h-3.5 w-3.5" />
                {t.studio.previewVoice}: {selectedVoice.name}
              </Button>
            )}
          </div>

          <div className="border-t border-neutral-100 pt-4 space-y-4">
            {/* Language */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-neutral-700">{t.studio.language}</label>
              <Select value={language} onChange={(e) => setLanguage(e.target.value as any)}>
                <option value="auto">{t.studio.langAuto}</option>
                <option value="en">{t.studio.langEn}</option>
                <option value="ar">{t.studio.langAr}</option>
              </Select>
            </div>

            {/* Emotion / style */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-neutral-700">{t.studio.emotion}</label>
              <Select value={emotion} onChange={(e) => setEmotion(e.target.value)}>
                {Object.entries(t.studio.emotions).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </Select>
            </div>

            {/* Speed */}
            <div className="space-y-2">
              <div className="flex justify-between text-xs">
                <span className="font-medium text-neutral-700">{t.studio.speed}</span>
                <span className="font-mono text-neutral-600">{speed.toFixed(2)}x</span>
              </div>
              <input
                type="range"
                min={0.6}
                max={1.6}
                step={0.05}
                value={speed}
                onChange={(e) => setSpeed(parseFloat(e.target.value))}
                className="vf-slider"
              />
            </div>

            {/* Pitch */}
            <div className="space-y-2">
              <div className="flex justify-between text-xs">
                <span className="font-medium text-neutral-700">{t.studio.pitch}</span>
                <span className="font-mono text-neutral-600">{pitch > 0 ? `+${pitch}` : pitch} st</span>
              </div>
              <input
                type="range"
                min={-6}
                max={6}
                step={0.5}
                value={pitch}
                onChange={(e) => setPitch(parseFloat(e.target.value))}
                className="vf-slider"
              />
            </div>

            {/* Stability */}
            <div className="space-y-2">
              <div className="flex justify-between text-xs">
                <span className="font-medium text-neutral-700">{t.studio.stability}</span>
                <span className="font-mono text-neutral-600">{Math.round(stability * 100)}%</span>
              </div>
              <input
                type="range"
                min={0.1}
                max={1.0}
                step={0.05}
                value={stability}
                onChange={(e) => setStability(parseFloat(e.target.value))}
                className="vf-slider"
              />
            </div>

            {/* Diffusion steps */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-neutral-700">{t.studio.quality}</label>
              <Select value={String(nfeStep)} onChange={(e) => setNfeStep(parseInt(e.target.value, 10))}>
                <option value="10">{t.studio.stepsFast}</option>
                <option value="16">{t.studio.stepsBalanced}</option>
                <option value="24">{t.studio.stepsHigh}</option>
              </Select>
            </div>

            {/* Export Format */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-neutral-700">{t.studio.exportFormat}</label>
              <div className="grid grid-cols-2 gap-2">
                {(['mp3', 'wav'] as const).map((fmt) => (
                  <button
                    key={fmt}
                    type="button"
                    onClick={() => setExportFormat(fmt)}
                    className={`rounded-xl border py-2 text-xs font-semibold uppercase transition-colors cursor-pointer ${
                      exportFormat === fmt
                        ? 'bg-black text-white border-black'
                        : 'bg-white text-neutral-700 border-neutral-200 hover:border-black'
                    }`}
                  >
                    {fmt}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <p className="text-[11px] text-neutral-500 border-t border-neutral-100 pt-3 leading-relaxed">
            {t.studio.cpuNote}
          </p>
        </Card>
      </div>
    </div>
  )
}
