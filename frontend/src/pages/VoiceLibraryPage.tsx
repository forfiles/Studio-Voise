import React, { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AudioLines, Edit3, Pause, Play, Plus, Search, Trash2 } from 'lucide-react'
import { apiFetch, fetchAudioBlobUrl, formatDate, formatDuration, VoiceModel } from '../api/client'
import { Alert, Badge, Button, Card, Input, Modal } from '../components/UI'
import { useI18n } from '../contexts/I18nContext'

export function VoiceLibraryPage() {
  const { t, lang } = useI18n()
  const navigate = useNavigate()
  const [voices, setVoices] = useState<VoiceModel[]>([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [error, setError] = useState<string | null>(null)

  const [playingId, setPlayingId] = useState<string | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const blobUrlRef = useRef<string | null>(null)

  const [renameTarget, setRenameTarget] = useState<VoiceModel | null>(null)
  const [renameValue, setRenameValue] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<VoiceModel | null>(null)
  const [busy, setBusy] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const list = await apiFetch<VoiceModel[]>('/api/voices')
      setVoices(list)
    } catch (e: any) {
      setError(e?.message || t.common.error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    return () => {
      audioRef.current?.pause()
      if (blobUrlRef.current) URL.revokeObjectURL(blobUrlRef.current)
    }
  }, [])

  const togglePreview = async (voice: VoiceModel) => {
    if (playingId === voice.id) {
      audioRef.current?.pause()
      setPlayingId(null)
      return
    }
    try {
      audioRef.current?.pause()
      if (blobUrlRef.current) URL.revokeObjectURL(blobUrlRef.current)
      const url = await fetchAudioBlobUrl(`/api/voices/${voice.id}/preview`)
      blobUrlRef.current = url
      const a = new Audio(url)
      a.onended = () => setPlayingId(null)
      audioRef.current = a
      setPlayingId(voice.id)
      await a.play()
    } catch (e: any) {
      setError(e?.message || 'Failed to preview audio.')
      setPlayingId(null)
    }
  }

  const handleRename = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!renameTarget || !renameValue.trim()) return
    setBusy(true)
    try {
      await apiFetch(`/api/voices/${renameTarget.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ name: renameValue.trim() }),
      })
      setRenameTarget(null)
      await load()
    } catch (err: any) {
      setError(err?.message || t.common.error)
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    setBusy(true)
    try {
      await apiFetch(`/api/voices/${deleteTarget.id}`, { method: 'DELETE' })
      setDeleteTarget(null)
      await load()
    } catch (err: any) {
      setError(err?.message || t.common.error)
    } finally {
      setBusy(false)
    }
  }

  const filtered = voices.filter(
    (v) =>
      v.name.toLowerCase().includes(query.toLowerCase()) ||
      v.language.toLowerCase().includes(query.toLowerCase())
  )

  return (
    <div className="space-y-6 vf-fade-in">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight">{t.library.title}</h1>
          <p className="mt-1 text-sm text-neutral-500">{t.library.subtitle}</p>
        </div>
        <Link to="/clone">
          <Button>
            <Plus className="h-4 w-4" />
            {t.library.newVoice}
          </Button>
        </Link>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      <div className="relative max-w-sm">
        <Search className="h-4 w-4 text-neutral-400 absolute start-3.5 top-1/2 -translate-y-1/2" />
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t.library.search}
          className="ps-10"
        />
      </div>

      {loading ? (
        <div className="py-12 text-center text-sm text-neutral-500">{t.common.loading}</div>
      ) : filtered.length === 0 ? (
        <Card className="p-12 text-center space-y-4">
          <p className="text-sm text-neutral-500">{t.library.empty}</p>
          <Link to="/clone">
            <Button size="md">{t.library.newVoice}</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((voice) => (
            <Card key={voice.id} className="p-5 flex flex-col justify-between gap-4 hover:border-black transition-colors">
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="truncate text-base font-semibold tracking-tight">{voice.name}</h3>
                    <div className="text-xs text-neutral-500 mt-0.5">
                      {t.library.created}: {formatDate(voice.created_at, lang)}
                    </div>
                  </div>
                  <Badge variant={voice.status === 'ready' ? 'solid' : 'outline'}>{voice.status}</Badge>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  <Badge variant="neutral" className="uppercase">
                    {voice.language}
                  </Badge>
                  <Badge variant="subtle">{formatDuration(voice.duration_sec)}</Badge>
                  {voice.quality_score > 0 && (
                    <Badge variant="subtle">
                      {t.library.quality}: {Math.round(voice.quality_score)}
                    </Badge>
                  )}
                </div>

                {voice.reference_text && (
                  <p className="line-clamp-2 text-xs text-neutral-500 bg-neutral-50 rounded-lg p-2.5 border border-neutral-100">
                    “{voice.reference_text}”
                  </p>
                )}

                {voice.error_message && (
                  <p className="text-xs text-white bg-neutral-950 rounded-lg p-2">{voice.error_message}</p>
                )}
              </div>

              <div className="space-y-2 pt-2 border-t border-neutral-100">
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => togglePreview(voice)}
                  >
                    {playingId === voice.id ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                    {playingId === voice.id ? t.library.stopPreview : t.library.preview}
                  </Button>
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={voice.status !== 'ready'}
                    onClick={() => navigate(`/studio?voice=${voice.id}`)}
                  >
                    <AudioLines className="h-3.5 w-3.5" />
                    {t.library.select}
                  </Button>
                </div>
                <div className="flex items-center justify-end gap-1">
                  <button
                    onClick={() => {
                      setRenameTarget(voice)
                      setRenameValue(voice.name)
                    }}
                    className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs text-neutral-600 hover:bg-neutral-100 hover:text-black cursor-pointer"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    {t.library.rename}
                  </button>
                  <button
                    onClick={() => setDeleteTarget(voice)}
                    className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs text-neutral-600 hover:bg-black hover:text-white cursor-pointer transition-colors"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    {t.library.delete}
                  </button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Rename Modal */}
      <Modal open={!!renameTarget} title={t.library.rename} onClose={() => setRenameTarget(null)}>
        <form onSubmit={handleRename} className="space-y-4">
          <Input value={renameValue} onChange={(e) => setRenameValue(e.target.value)} required autoFocus />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setRenameTarget(null)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={busy}>
              {t.common.save}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Modal */}
      <Modal open={!!deleteTarget} title={t.library.delete} onClose={() => setDeleteTarget(null)}>
        <div className="space-y-4">
          <p className="text-sm text-neutral-600">{t.library.deleteConfirm}</p>
          {deleteTarget && (
            <div className="rounded-xl border border-neutral-200 bg-neutral-50 p-3 text-sm font-semibold">
              {deleteTarget.name}
            </div>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleteTarget(null)}>
              {t.common.cancel}
            </Button>
            <Button variant="danger" loading={busy} onClick={handleDelete}>
              {t.library.delete}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
