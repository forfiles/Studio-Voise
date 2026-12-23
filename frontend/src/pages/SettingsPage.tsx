import React, { useEffect, useState } from 'react'
import { CheckCircle2, Cpu, ShieldCheck, Trash2 } from 'lucide-react'
import { apiFetch, SystemInfo } from '../api/client'
import { Alert, Badge, Button, Card, Input, Modal } from '../components/UI'
import { useAuth } from '../contexts/AuthContext'
import { useI18n } from '../contexts/I18nContext'

interface AuditEntry {
  id: string
  action: string
  resource_type: string
  resource_id: string
  details: Record<string, any>
  created_at: string
}

export function SettingsPage() {
  const { user, refreshUser, setTokenAndUser, logout } = useAuth()
  const { t, lang, setLang } = useI18n()
  const [tab, setTab] = useState<'profile' | 'engine' | 'audit'>('profile')

  const [fullName, setFullName] = useState(user?.full_name || '')
  const [curPw, setCurPw] = useState('')
  const [newPw, setNewPw] = useState('')
  const [feedback, setFeedback] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const [sysInfo, setSysInfo] = useState<SystemInfo | null>(null)
  const [logs, setLogs] = useState<AuditEntry[]>([])

  const [deleteOpen, setDeleteOpen] = useState(false)
  const [confirmText, setConfirmText] = useState('')

  useEffect(() => {
    setFullName(user?.full_name || '')
  }, [user?.full_name])

  useEffect(() => {
    if (tab === 'engine' && !sysInfo) {
      apiFetch<SystemInfo>('/api/system/engines').then(setSysInfo).catch(() => {})
    }
    if (tab === 'audit') {
      apiFetch<AuditEntry[]>('/api/system/audit-logs').then(setLogs).catch(() => {})
    }
  }, [tab])

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    setFeedback(null)
    setError(null)
    setSaving(true)
    try {
      await apiFetch('/api/auth/profile', {
        method: 'PATCH',
        body: JSON.stringify({ full_name: fullName.trim(), preferred_language: lang }),
      })
      await refreshUser()
      setFeedback(t.settings.saved)
    } catch (err: any) {
      setError(err?.message || t.common.error)
    } finally {
      setSaving(false)
    }
  }

  const updatePassword = async (e: React.FormEvent) => {
    e.preventDefault()
    setFeedback(null)
    setError(null)
    setSaving(true)
    try {
      const res = await apiFetch<{ access_token: string; message: string }>('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      })
      await setTokenAndUser(res.access_token)
      setCurPw('')
      setNewPw('')
      setFeedback(res.message)
    } catch (err: any) {
      setError(err?.message || t.common.error)
    } finally {
      setSaving(false)
    }
  }

  const handleDeleteAccount = async () => {
    if (confirmText !== 'DELETE') return
    setSaving(true)
    try {
      await apiFetch('/api/auth/account', { method: 'DELETE' })
      await logout()
    } catch (err: any) {
      setError(err?.message || t.common.error)
      setSaving(false)
    }
  }

  return (
    <div className="space-y-6 vf-fade-in">
      <div>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight">{t.settings.title}</h1>
        <p className="mt-1 text-sm text-neutral-500">{t.settings.subtitle}</p>
      </div>

      {/* Tabs */}
      <div className="inline-flex flex-wrap rounded-xl border border-neutral-200 bg-neutral-50 p-1 gap-1">
        {(
          [
            ['profile', t.settings.profileTab],
            ['engine', t.settings.engineTab],
            ['audit', t.settings.auditTab],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => {
              setTab(key)
              setFeedback(null)
              setError(null)
            }}
            className={`rounded-lg px-4 py-2 text-xs font-medium transition-colors cursor-pointer ${
              tab === key ? 'bg-black text-white' : 'text-neutral-600 hover:text-black'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {feedback && <Alert variant="success">{feedback}</Alert>}
      {error && <Alert variant="error">{error}</Alert>}

      {tab === 'profile' && (
        <div className="space-y-6 max-w-2xl">
          <Card className="p-6">
            <form onSubmit={saveProfile} className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-neutral-700">{t.auth.fullName}</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} required />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-neutral-700">{t.auth.email}</label>
                <Input value={user?.email || ''} disabled className="bg-neutral-50 text-neutral-500" />
              </div>
              <div className="flex items-center gap-2">
                {(['en', 'ar'] as const).map((l) => (
                  <button
                    key={l}
                    type="button"
                    onClick={() => setLang(l)}
                    className={`rounded-xl border px-3.5 py-2 text-xs font-medium cursor-pointer ${
                      lang === l ? 'bg-black text-white border-black' : 'bg-white border-neutral-200 hover:border-black'
                    }`}
                  >
                    {l === 'en' ? 'English (LTR)' : 'العربية (RTL)'}
                  </button>
                ))}
              </div>
              <Button type="submit" loading={saving}>
                {t.settings.saveProfile}
              </Button>
            </form>
          </Card>

          <Card className="p-6">
            <h2 className="text-sm font-semibold mb-4">{t.settings.changePassword}</h2>
            <form onSubmit={updatePassword} className="space-y-4">
              <Input
                type="password"
                placeholder={t.settings.currentPassword}
                value={curPw}
                onChange={(e) => setCurPw(e.target.value)}
                required
              />
              <Input
                type="password"
                placeholder={t.settings.newPassword}
                minLength={8}
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                required
              />
              <Button type="submit" variant="secondary" className="border-black" loading={saving}>
                {t.settings.updatePassword}
              </Button>
            </form>
          </Card>

          <Card className="p-6 border-neutral-300 space-y-3">
            <h2 className="text-sm font-semibold">{t.settings.dangerZone}</h2>
            <p className="text-xs text-neutral-600">{t.settings.deleteAccountDesc}</p>
            <Button variant="danger" size="sm" onClick={() => setDeleteOpen(true)}>
              <Trash2 className="h-3.5 w-3.5" />
              {t.settings.deleteAccountBtn}
            </Button>
          </Card>
        </div>
      )}

      {tab === 'engine' && (
        <div className="space-y-6">
          {sysInfo ? (
            <>
              <Card className="p-6 space-y-4">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <Cpu className="h-4 w-4" />
                  {t.settings.hardware}
                </div>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
                  <div className="rounded-xl border border-neutral-200 p-3.5">
                    <div className="text-neutral-500">{t.settings.device}</div>
                    <div className="mt-1 font-semibold uppercase font-mono">{sysInfo.hardware.active_device}</div>
                  </div>
                  <div className="rounded-xl border border-neutral-200 p-3.5">
                    <div className="text-neutral-500">{t.settings.cpu}</div>
                    <div className="mt-1 font-semibold font-mono">{sysInfo.hardware.cpu_count}</div>
                  </div>
                  <div className="rounded-xl border border-neutral-200 p-3.5">
                    <div className="text-neutral-500">{t.settings.pytorch}</div>
                    <div className="mt-1 font-semibold font-mono">{sysInfo.hardware.torch_version || '—'}</div>
                  </div>
                  <div className="rounded-xl border border-neutral-200 p-3.5">
                    <div className="text-neutral-500">{t.settings.database}</div>
                    <div className="mt-1 font-semibold uppercase">{sysInfo.database_backend}</div>
                  </div>
                  <div className="rounded-xl border border-neutral-200 p-3.5">
                    <div className="text-neutral-500">{t.settings.queue}</div>
                    <div className="mt-1 font-semibold">{sysInfo.task_queue}</div>
                  </div>
                  <div className="rounded-xl border border-neutral-200 p-3.5">
                    <div className="text-neutral-500">{t.settings.ffmpeg}</div>
                    <div className="mt-1 font-semibold">{sysInfo.ffmpeg_available ? 'Installed' : 'Missing'}</div>
                  </div>
                  <div className="rounded-xl border border-neutral-200 p-3.5 col-span-2">
                    <div className="text-neutral-500">{t.settings.encryption}</div>
                    <div className="mt-1 font-semibold">
                      {sysInfo.storage_encryption ? t.settings.enabled : t.settings.configuredOptional}
                    </div>
                  </div>
                </div>
              </Card>

              <div className="space-y-3">
                <h2 className="text-sm font-semibold">{t.settings.engines}</h2>
                <div className="grid md:grid-cols-2 gap-4">
                  {sysInfo.engines.map((eng) => (
                    <Card key={eng.id} className="p-5 space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="text-sm font-semibold">{eng.name}</div>
                          <div className="text-[11px] text-neutral-500 font-mono">{eng.id}</div>
                        </div>
                        <Badge variant={eng.available ? 'solid' : 'outline'}>
                          {eng.available ? t.dashboard.ready : t.dashboard.offline}
                        </Badge>
                      </div>
                      <p className="text-xs text-neutral-600 leading-relaxed">{eng.description}</p>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant={eng.commercial_allowed ? 'neutral' : 'outline'}>
                          {eng.commercial_allowed ? t.settings.commercialYes : t.settings.commercialNo}
                        </Badge>
                        <Badge variant="subtle">
                          {eng.supports_voice_cloning ? t.settings.cloningYes : t.settings.presetOnly}
                        </Badge>
                        <Badge variant="subtle">{eng.min_ram_gb} GB+ RAM</Badge>
                      </div>
                      <div className="text-[11px] text-neutral-500 border-t border-neutral-100 pt-2.5 space-y-1">
                        <div>
                          <strong>License:</strong> {eng.license}
                        </div>
                        <div>
                          <strong>Languages:</strong> {eng.languages.join(', ').toUpperCase()}
                        </div>
                        <div>
                          <strong>Status:</strong> {eng.status_message}
                        </div>
                      </div>
                    </Card>
                  ))}
                </div>
              </div>
            </>
          ) : (
            <div className="py-12 text-center text-sm text-neutral-500">{t.common.loading}</div>
          )}
        </div>
      )}

      {tab === 'audit' && (
        <Card className="p-6 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <ShieldCheck className="h-4 w-4" />
            {t.settings.auditTab}
          </div>
          {logs.length === 0 ? (
            <div className="py-8 text-center text-xs text-neutral-500">No events recorded yet.</div>
          ) : (
            <div className="divide-y divide-neutral-100">
              {logs.map((entry) => (
                <div key={entry.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-neutral-500 shrink-0" />
                    <span className="font-mono font-medium">{entry.action}</span>
                    {entry.resource_type && <Badge variant="subtle">{entry.resource_type}</Badge>}
                  </div>
                  <span className="text-neutral-500 font-mono">
                    {new Date(entry.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      <Modal open={deleteOpen} title={t.settings.deleteAccountBtn} onClose={() => setDeleteOpen(false)}>
        <div className="space-y-4">
          <p className="text-sm text-neutral-600">{t.settings.deleteAccountConfirm}</p>
          <Input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} placeholder="DELETE" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleteOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button variant="danger" disabled={confirmText !== 'DELETE'} loading={saving} onClick={handleDeleteAccount}>
              {t.settings.deleteAccountBtn}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
