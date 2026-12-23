import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Download, Pause, Play, RotateCcw } from 'lucide-react'
import { formatDuration } from '../api/client'

interface WaveformPlayerProps {
  src: string | null
  title?: string
  subtitle?: string
  durationHint?: number
  onDownload?: () => void
  downloadLabel?: string
  compact?: boolean
}

export function WaveformPlayer({
  src,
  title,
  subtitle,
  durationHint,
  onDownload,
  downloadLabel = 'Download',
  compact = false,
}: WaveformPlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(durationHint || 0)

  // Deterministic visual bars per source URL
  const bars = useMemo(() => {
    const count = compact ? 36 : 56
    const seed = (src || 'default').split('').reduce((a, c) => a + c.charCodeAt(0), 7)
    return Array.from({ length: count }, (_, i) => {
      const v = Math.abs(Math.sin(i * 0.42 + seed * 0.17) * 0.65 + Math.cos(i * 0.91 + seed * 0.09) * 0.35)
      return Math.max(16, Math.round(v * 100))
    })
  }, [src, compact])

  useEffect(() => {
    setPlaying(false)
    setCurrentTime(0)
    setDuration(durationHint || 0)
  }, [src, durationHint])

  const togglePlay = async () => {
    const el = audioRef.current
    if (!el || !src) return
    if (playing) {
      el.pause()
    } else {
      try {
        await el.play()
      } catch {
        setPlaying(false)
      }
    }
  }

  const seek = (ratio: number) => {
    const el = audioRef.current
    if (!el || !duration) return
    const t = Math.max(0, Math.min(duration, ratio * duration))
    el.currentTime = t
    setCurrentTime(t)
  }

  const progress = duration > 0 ? Math.min(1, currentTime / duration) : 0

  return (
    <div className={`rounded-2xl border border-neutral-200 bg-neutral-50/70 ${compact ? 'p-3' : 'p-4'}`}>
      {src && (
        <audio
          ref={audioRef}
          src={src}
          preload="metadata"
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onEnded={() => {
            setPlaying(false)
            setCurrentTime(0)
          }}
          onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
          onLoadedMetadata={(e) => {
            if (isFinite(e.currentTarget.duration)) setDuration(e.currentTarget.duration)
          }}
        />
      )}

      {(title || subtitle) && (
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="min-w-0">
            {title && <div className="truncate text-sm font-semibold text-black">{title}</div>}
            {subtitle && <div className="truncate text-xs text-neutral-500">{subtitle}</div>}
          </div>
          {onDownload && (
            <button
              onClick={onDownload}
              className="inline-flex items-center gap-1.5 rounded-lg border border-neutral-200 bg-white px-2.5 py-1.5 text-xs font-medium text-black hover:border-black transition-colors cursor-pointer shrink-0"
            >
              <Download className="h-3.5 w-3.5" />
              {downloadLabel}
            </button>
          )}
        </div>
      )}

      <div className="flex items-center gap-3">
        <button
          onClick={togglePlay}
          disabled={!src}
          className={`flex shrink-0 items-center justify-center rounded-full bg-black text-white hover:bg-neutral-800 disabled:opacity-40 transition-transform active:scale-95 cursor-pointer ${
            compact ? 'h-9 w-9' : 'h-11 w-11'
          }`}
          aria-label={playing ? 'Pause' : 'Play'}
        >
          {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 translate-x-[1px]" />}
        </button>

        {/* Interactive waveform */}
        <div
          className={`flex-1 flex items-center gap-[2px] cursor-pointer select-none ${compact ? 'h-8' : 'h-12'}`}
          dir="ltr"
          onClick={(e) => {
            const rect = e.currentTarget.getBoundingClientRect()
            seek((e.clientX - rect.left) / rect.width)
          }}
        >
          {bars.map((h, i) => {
            const active = i / bars.length <= progress
            return (
              <div
                key={i}
                style={{ height: `${h}%` }}
                className={`flex-1 rounded-full transition-colors duration-100 ${active ? 'bg-black' : 'bg-neutral-300'}`}
              />
            )
          })}
        </div>

        <div className="flex items-center gap-2 shrink-0 text-[11px] font-mono text-neutral-600" dir="ltr">
          <span>{formatDuration(currentTime)}</span>
          <span className="text-neutral-300">/</span>
          <span>{formatDuration(duration)}</span>
        </div>

        {!compact && src && (
          <button
            onClick={() => seek(0)}
            className="rounded-lg p-1.5 text-neutral-500 hover:bg-neutral-200 hover:text-black cursor-pointer transition-colors"
            title="Restart"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    </div>
  )
}
