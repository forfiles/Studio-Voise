import React, { useEffect, useRef, useState } from 'react'
import { Mic, Square } from 'lucide-react'
import { Button } from './UI'
import { useI18n } from '../contexts/I18nContext'

interface VoiceRecorderProps {
  onRecorded: (file: File) => void
}

function encodeWav(chunks: Float32Array[], sampleRate: number): Blob {
  const totalLen = chunks.reduce((sum, c) => sum + c.length, 0)
  const buffer = new ArrayBuffer(44 + totalLen * 2)
  const view = new DataView(buffer)

  const writeStr = (offset: number, s: string) => {
    for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i))
  }

  writeStr(0, 'RIFF')
  view.setUint32(4, 36 + totalLen * 2, true)
  writeStr(8, 'WAVE')
  writeStr(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  writeStr(36, 'data')
  view.setUint32(40, totalLen * 2, true)

  let offset = 44
  for (const chunk of chunks) {
    for (let i = 0; i < chunk.length; i++) {
      const s = Math.max(-1, Math.min(1, chunk[i]))
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true)
      offset += 2
    }
  }
  return new Blob([buffer], { type: 'audio/wav' })
}

export function VoiceRecorder({ onRecorded }: VoiceRecorderProps) {
  const { t } = useI18n()
  const [recording, setRecording] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [levels, setLevels] = useState<number[]>(Array(32).fill(8))

  const ctxRef = useRef<AudioContext | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const processorRef = useRef<ScriptProcessorNode | null>(null)
  const chunksRef = useRef<Float32Array[]>([])
  const timerRef = useRef<number | null>(null)
  const sampleRateRef = useRef<number>(44100)

  const cleanup = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current)
      timerRef.current = null
    }
    processorRef.current?.disconnect()
    processorRef.current = null
    streamRef.current?.getTracks().forEach((tr) => tr.stop())
    streamRef.current = null
    if (ctxRef.current) {
      ctxRef.current.close().catch(() => {})
      ctxRef.current = null
    }
  }

  useEffect(() => cleanup, [])

  const start = async () => {
    setError(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false },
      })
      const ctx = new AudioContext()
      const src = ctx.createMediaStreamSource(stream)
      const processor = ctx.createScriptProcessor(4096, 1, 1)

      chunksRef.current = []
      sampleRateRef.current = ctx.sampleRate

      processor.onaudioprocess = (ev) => {
        const input = ev.inputBuffer.getChannelData(0)
        chunksRef.current.push(new Float32Array(input))
        let sum = 0
        for (let i = 0; i < input.length; i++) sum += input[i] * input[i]
        const rms = Math.sqrt(sum / input.length)
        const level = Math.min(100, Math.max(6, Math.round(rms * 380)))
        setLevels((prev) => [...prev.slice(1), level])
      }

      src.connect(processor)
      processor.connect(ctx.destination)

      streamRef.current = stream
      ctxRef.current = ctx
      processorRef.current = processor
      setElapsed(0)
      setRecording(true)

      timerRef.current = window.setInterval(() => {
        setElapsed((s) => s + 1)
      }, 1000)
    } catch (e: any) {
      setError(e?.message || 'Microphone access denied or unavailable.')
      cleanup()
    }
  }

  const stop = () => {
    const chunks = chunksRef.current
    const sr = sampleRateRef.current
    cleanup()
    setRecording(false)
    setLevels(Array(32).fill(8))
    if (chunks.length > 0) {
      const wavBlob = encodeWav(chunks, sr)
      const file = new File([wavBlob], `mic_recording_${Date.now()}.wav`, { type: 'audio/wav' })
      onRecorded(file)
    }
  }

  const mm = Math.floor(elapsed / 60)
  const ss = (elapsed % 60).toString().padStart(2, '0')

  return (
    <div className="rounded-2xl border border-neutral-200 bg-neutral-50/70 p-6 text-center space-y-4">
      {/* Live waveform bars */}
      <div className="mx-auto flex h-16 max-w-sm items-center justify-center gap-1" dir="ltr">
        {levels.map((lvl, i) => (
          <div
            key={i}
            style={{ height: `${lvl}%` }}
            className={`w-1.5 rounded-full transition-all duration-75 ${recording ? 'bg-black' : 'bg-neutral-300'}`}
          />
        ))}
      </div>

      <div className="flex items-center justify-center gap-2 text-sm font-mono font-medium">
        {recording && <span className="h-2.5 w-2.5 rounded-full bg-black vf-pulse" />}
        <span>{recording ? `${t.clone.recording} ${mm}:${ss}` : `${mm}:${ss}`}</span>
      </div>

      <p className="text-xs text-neutral-500 max-w-md mx-auto">{t.clone.recHint}</p>

      {error && <div className="text-xs text-black bg-neutral-200 rounded-lg px-3 py-2">{error}</div>}

      <div>
        {!recording ? (
          <Button onClick={start} size="lg" type="button">
            <Mic className="h-4 w-4" />
            {t.clone.startRec}
          </Button>
        ) : (
          <Button onClick={stop} size="lg" variant="secondary" type="button" className="border-black">
            <Square className="h-4 w-4 fill-black" />
            {t.clone.stopRec}
          </Button>
        )}
      </div>
    </div>
  )
}
