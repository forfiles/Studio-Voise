import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  AudioLines,
  Clock,
  Cpu,
  FileAudio,
  Mic,
  Type,
  Users,
} from 'lucide-react'
import { apiFetch, DashboardData, formatDate, formatDuration } from '../api/client'
import { Badge, Button, Card } from '../components/UI'
import { useAuth } from '../contexts/AuthContext'
import { useI18n } from '../contexts/I18nContext'

export function DashboardPage() {
  const { user } = useAuth()
  const { t, lang } = useI18n()
  const [data, setData] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiFetch<DashboardData>('/api/dashboard')
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const firstName = user?.full_name?.split(' ')[0] || ''

  const stats = [
    { label: t.dashboard.totalVoices, value: data?.total_voices ?? 0, icon: Users },
    { label: t.dashboard.totalAudio, value: data?.total_generations ?? 0, icon: FileAudio },
    { label: t.dashboard.totalChars, value: (data?.total_characters ?? 0).toLocaleString(), icon: Type },
    { label: t.dashboard.totalDuration, value: formatDuration(data?.total_audio_duration_sec ?? 0), icon: Clock },
  ]

  return (
    <div className="space-y-8 vf-fade-in">
      {/* Welcome header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight">
            {t.dashboard.welcome}
            {firstName ? `, ${firstName}` : ''}
          </h1>
          <p className="mt-1 text-sm text-neutral-500">{t.dashboard.subtitle}</p>
        </div>

        <div className="flex items-center gap-2 rounded-full border border-neutral-200 bg-neutral-50 px-3.5 py-2 self-start">
          <span
            className={`h-2 w-2 rounded-full ${data?.active_engine?.available ? 'bg-black' : 'bg-neutral-400'}`}
          />
          <Cpu className="h-3.5 w-3.5 text-neutral-700" />
          <span className="text-xs font-medium text-neutral-800">
            {data?.active_engine?.name || 'SILMA-TTS v1'}
          </span>
          <Badge variant={data?.active_engine?.available ? 'solid' : 'outline'}>
            {data?.active_engine?.available ? t.dashboard.ready : t.dashboard.offline}
          </Badge>
        </div>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {stats.map(({ label, value, icon: Icon }) => (
          <Card key={label} className="p-5">
            <div className="flex items-center justify-between text-neutral-500">
              <span className="text-xs font-medium">{label}</span>
              <Icon className="h-4 w-4" />
            </div>
            <div className="mt-3 text-2xl sm:text-3xl font-semibold tracking-tight">
              {loading ? '—' : value}
            </div>
          </Card>
        ))}
      </div>

      {/* Quick Actions */}
      <div>
        <h2 className="text-sm font-semibold tracking-tight mb-3">{t.dashboard.quickActions}</h2>
        <div className="grid md:grid-cols-2 gap-4">
          <Card className="p-6 flex flex-col justify-between gap-5 hover:border-black transition-colors">
            <div className="space-y-2">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-black text-white">
                <Mic className="h-5 w-5" />
              </div>
              <h3 className="text-lg font-semibold tracking-tight pt-1">{t.dashboard.cloneCta}</h3>
              <p className="text-sm text-neutral-500">{t.dashboard.cloneCtaSub}</p>
            </div>
            <Link to="/clone">
              <Button size="md">
                {t.clone.uploadYourVoice}
                <ArrowRight className="h-4 w-4 rtl:rotate-180" />
              </Button>
            </Link>
          </Card>

          <Card className="p-6 flex flex-col justify-between gap-5 hover:border-black transition-colors">
            <div className="space-y-2">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-neutral-200 bg-neutral-50 text-black">
                <AudioLines className="h-5 w-5" />
              </div>
              <h3 className="text-lg font-semibold tracking-tight pt-1">{t.dashboard.ttsCta}</h3>
              <p className="text-sm text-neutral-500">{t.dashboard.ttsCtaSub}</p>
            </div>
            <Link to="/studio">
              <Button size="md" variant="secondary" className="border-black">
                {t.studio.generateBtn}
                <ArrowRight className="h-4 w-4 rtl:rotate-180" />
              </Button>
            </Link>
          </Card>
        </div>
      </div>

      {/* Saved Voices & Recent Activity */}
      <div className="grid lg:grid-cols-2 gap-6">
        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">{t.dashboard.savedVoices}</h2>
            <Link to="/library" className="text-xs font-medium text-neutral-500 hover:text-black">
              {t.dashboard.viewAll}
            </Link>
          </div>
          {!data?.recent_voices?.length ? (
            <div className="py-10 text-center text-sm text-neutral-500">{t.dashboard.noVoices}</div>
          ) : (
            <div className="divide-y divide-neutral-100">
              {data.recent_voices.map((v) => (
                <div key={v.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium">{v.name}</div>
                    <div className="flex items-center gap-2 text-xs text-neutral-500 mt-0.5">
                      <span className="uppercase">{v.language}</span>
                      <span>·</span>
                      <span>{formatDuration(v.duration_sec)}</span>
                      <span>·</span>
                      <span>{formatDate(v.created_at, lang)}</span>
                    </div>
                  </div>
                  <Badge variant={v.status === 'ready' ? 'solid' : 'neutral'}>{v.status}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">{t.dashboard.recentActivity}</h2>
            <Link to="/history" className="text-xs font-medium text-neutral-500 hover:text-black">
              {t.dashboard.viewAll}
            </Link>
          </div>
          {!data?.recent_generations?.length ? (
            <div className="py-10 text-center text-sm text-neutral-500">{t.dashboard.noActivity}</div>
          ) : (
            <div className="divide-y divide-neutral-100">
              {data.recent_generations.map((g) => (
                <div key={g.id} className="py-3 space-y-1">
                  <div className="flex items-center justify-between gap-3">
                    <span className="truncate text-xs font-semibold">{g.voice_name_snapshot}</span>
                    <span className="text-[11px] font-mono text-neutral-500 shrink-0">
                      {formatDuration(g.duration_sec)} · {g.export_format.toUpperCase()}
                    </span>
                  </div>
                  <p className="truncate text-xs text-neutral-500">{g.text}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
