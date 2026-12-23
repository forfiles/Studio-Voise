import React, { useEffect, useState } from 'react'
import { Download, Search, Trash2 } from 'lucide-react'
import {
  apiFetch,
  AudioGeneration,
  downloadProtectedFile,
  fetchAudioBlobUrl,
  formatDate,
  formatDuration,
  VoiceModel,
} from '../api/client'
import { Alert, Badge, Button, Card, Input, Modal, Select } from '../components/UI'
import { WaveformPlayer } from '../components/WaveformPlayer'
import { useI18n } from '../contexts/I18nContext'

export function HistoryPage() {
  const { t, lang } = useI18n()
  const [items, setItems] = useState<AudioGeneration[]>([])
  const [voices, setVoices] = useState<VoiceModel[]>([])
  const [loading, setLoading] = useState(true)
  const [q, setQ] = useState('')
  const [voiceFilter, setVoiceFilter] = useState('')
  const [error, setError] = useState<string | null>(null)

  const [audioUrls, setAudioUrls] = useState<Record<string, string>>({})
  const [loadingAudioId, setLoadingAudioId] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<AudioGeneration | null>(null)
  const [busy, setBusy] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const qs = new URLSearchParams()
      if (q.trim()) qs.set('q', q.trim())
      if (voiceFilter) qs.set('voice_id', voiceFilter)
      const [hist, vlist] = await Promise.all([
        apiFetch<AudioGeneration[]>(`/api/tts/history?${qs.toString()}`),
        apiFetch<VoiceModel[]>('/api/voices'),
      ])
      setItems(hist)
      setVoices(vlist)
    } catch (e: any) {
      setError(e?.message || t.common.error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [voiceFilter])

  useEffect(() => {
    return () => {
      Object.values(audioUrls).forEach((u) => URL.revokeObjectURL(u))
    }
  }, [audioUrls])

  const loadPlayer = async (gen: AudioGeneration) => {
    if (audioUrls[gen.id]) return
    setLoadingAudioId(gen.id)
    try {
      const url = await fetchAudioBlobUrl(`/api/tts/${gen.id}/audio?fmt=${gen.export_format}`)
      setAudioUrls((prev) => ({ ...prev, [gen.id]: url }))
    } catch (e: any) {
      setError(e?.message || 'Failed to load audio.')
    } finally {
      setLoadingAudioId(null)
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    setBusy(true)
    try {
      await apiFetch(`/api/tts/${deleteTarget.id}`, { method: 'DELETE' })
      setDeleteTarget(null)
      await load()
    } catch (e: any) {
      setError(e?.message || t.common.error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6 vf-fade-in">
      <div>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight">{t.history.title}</h1>
        <p className="mt-1 text-sm text-neutral-500">{t.history.subtitle}</p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      <div className="flex flex-col sm:flex-row gap-3">
        <form
          className="relative flex-1 max-w-md"
          onSubmit={(e) => {
            e.preventDefault()
            load()
          }}
        >
          <Search className="h-4 w-4 text-neutral-400 absolute start-3.5 top-1/2 -translate-y-1/2" />
          <Input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t.history.search}
            className="ps-10"
          />
        </form>
        <Select value={voiceFilter} onChange={(e) => setVoiceFilter(e.target.value)} className="sm:w-56">
          <option value="">{t.history.allVoices}</option>
          {voices.map((v) => (
            <option key={v.id} value={v.id}>
              {v.name}
            </option>
          ))}
        </Select>
      </div>

      {loading ? (
        <div className="py-12 text-center text-sm text-neutral-500">{t.common.loading}</div>
      ) : items.length === 0 ? (
        <Card className="p-12 text-center text-sm text-neutral-500">{t.history.empty}</Card>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <Card key={item.id} className="p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="solid">{item.voice_name_snapshot || 'Voice'}</Badge>
                  <Badge variant="neutral" className="uppercase">
                    {item.language}
                  </Badge>
                  <Badge variant="subtle">{formatDuration(item.duration_sec)}</Badge>
                  <Badge variant="subtle">{item.export_format.toUpperCase()}</Badge>
                  <span className="text-xs text-neutral-500">{formatDate(item.created_at, lang)}</span>
                </div>
                <div className="flex items-center gap-2">
                  {item.status === 'ready' && (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          downloadProtectedFile(
                            `/api/tts/${item.id}/audio?fmt=${item.export_format}&download=true`,
                            `voxforge_${item.id.slice(0, 8)}.${item.export_format}`
                          )
                        }
                      >
                        <Download className="h-3.5 w-3.5" />
                        {t.history.download}
                      </Button>
                    </>
                  )}
                  <button
                    onClick={() => setDeleteTarget(item)}
                    className="rounded-lg p-2 text-neutral-500 hover:bg-black hover:text-white transition-colors cursor-pointer"
                    title={t.history.delete}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              <p className="text-sm text-neutral-800 leading-relaxed" dir="auto">
                {item.text}
              </p>

              {item.status === 'ready' && (
                <div>
                  {audioUrls[item.id] ? (
                    <WaveformPlayer src={audioUrls[item.id]} durationHint={item.duration_sec} compact />
                  ) : (
                    <Button size="sm" variant="secondary" loading={loadingAudioId === item.id} onClick={() => loadPlayer(item)}>
                      {t.history.play}
                    </Button>
                  )}
                </div>
              )}

              {item.status === 'failed' && item.error_message && (
                <div className="rounded-lg bg-neutral-950 px-3 py-2 text-xs text-white">{item.error_message}</div>
              )}
            </Card>
          ))}
        </div>
      )}

      <Modal open={!!deleteTarget} title={t.history.delete} onClose={() => setDeleteTarget(null)}>
        <div className="space-y-4">
          <p className="text-sm text-neutral-600">{t.history.deleteConfirm}</p>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleteTarget(null)}>
              {t.common.cancel}
            </Button>
            <Button variant="danger" loading={busy} onClick={handleDelete}>
              {t.history.delete}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
