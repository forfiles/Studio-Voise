import React, { useState } from 'react'
import { Globe, Lock, ShieldCheck } from 'lucide-react'
import { apiFetch } from '../api/client'
import { Alert, Button, Card, Input, LogoMark } from '../components/UI'
import { useAuth } from '../contexts/AuthContext'
import { useI18n } from '../contexts/I18nContext'

type Mode = 'login' | 'register' | 'forgot' | 'reset'

export function AuthPage() {
  const { login, register } = useAuth()
  const { t, lang, toggleLang } = useI18n()
  const [mode, setMode] = useState<Mode>('login')
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [resetToken, setResetToken] = useState('')
  const [devToken, setDevToken] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [info, setInfo] = useState<string | null>(null)

  const clearFeedback = () => {
    setError(null)
    setInfo(null)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    clearFeedback()
    setLoading(true)
    try {
      if (mode === 'login') {
        await login(email, password)
      } else if (mode === 'register') {
        await register(email, fullName, password, lang)
      } else if (mode === 'forgot') {
        const res = await apiFetch<{ message: string; dev_reset_token?: string }>('/api/auth/forgot-password', {
          method: 'POST',
          body: JSON.stringify({ email }),
        })
        setInfo(res.message)
        if (res.dev_reset_token) {
          setDevToken(res.dev_reset_token)
          setResetToken(res.dev_reset_token)
        }
      } else if (mode === 'reset') {
        const res = await apiFetch<{ message: string }>('/api/auth/reset-password', {
          method: 'POST',
          body: JSON.stringify({ token: resetToken, new_password: password }),
        })
        setInfo(res.message)
        setMode('login')
        setPassword('')
      }
    } catch (err: any) {
      setError(err?.message || t.common.error)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-white text-black grid lg:grid-cols-2">
      {/* Left minimalist editorial panel */}
      <div className="hidden lg:flex flex-col justify-between border-e border-neutral-200 bg-neutral-50 p-12">
        <div className="flex items-center gap-3">
          <LogoMark size={36} />
          <div>
            <div className="text-lg font-bold tracking-tight">{t.brand}</div>
            <div className="text-xs text-neutral-500">{t.tagline}</div>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-neutral-300 bg-white px-3 py-1 text-xs font-medium">
            <ShieldCheck className="h-3.5 w-3.5" />
            {t.selfHostedBadge}
          </div>
          <h1 className="text-4xl font-semibold tracking-tight leading-[1.15]">{t.auth.heroTitle}</h1>
          <p className="text-base text-neutral-600 leading-relaxed">{t.auth.heroDesc}</p>

          {/* Minimal waveform graphic */}
          <div className="flex items-center gap-1.5 h-16 pt-4" dir="ltr">
            {[18, 36, 62, 42, 85, 96, 58, 72, 34, 88, 64, 48, 92, 44, 28, 76, 54, 30, 68, 40, 22].map((h, i) => (
              <div key={i} className="w-1.5 rounded-full bg-black" style={{ height: `${h}%` }} />
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs text-neutral-500">
          <Lock className="h-3.5 w-3.5" />
          <span>{t.auth.privacyNote}</span>
        </div>
      </div>

      {/* Right auth form */}
      <div className="flex flex-col justify-between p-6 sm:p-10">
        <div className="flex items-center justify-between">
          <div className="flex lg:hidden items-center gap-2.5">
            <LogoMark size={28} />
            <span className="font-bold tracking-tight">{t.brand}</span>
          </div>
          <div className="ms-auto">
            <button
              onClick={toggleLang}
              className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-200 px-3 py-1.5 text-xs font-medium hover:border-black transition-colors cursor-pointer"
            >
              <Globe className="h-3.5 w-3.5" />
              {lang === 'en' ? 'العربية' : 'English'}
            </button>
          </div>
        </div>

        <div className="mx-auto w-full max-w-sm my-auto py-8 vf-fade-in">
          <div className="mb-7 space-y-1.5">
            <h2 className="text-2xl font-semibold tracking-tight">
              {mode === 'login' && t.auth.welcomeBack}
              {mode === 'register' && t.auth.registerTitle}
              {mode === 'forgot' && t.auth.forgotTitle}
              {mode === 'reset' && t.auth.resetTitle}
            </h2>
            <p className="text-sm text-neutral-500">
              {mode === 'login' && t.auth.welcomeSub}
              {mode === 'register' && t.auth.registerSub}
              {mode === 'forgot' && t.auth.forgotSub}
              {mode === 'reset' && t.auth.resetSub}
            </p>
          </div>

          <Card className="p-6">
            <form onSubmit={handleSubmit} className="space-y-4">
              {error && <Alert variant="error">{error}</Alert>}
              {info && <Alert variant="info">{info}</Alert>}

              {devToken && mode === 'forgot' && (
                <div className="rounded-xl border border-neutral-300 bg-neutral-50 p-3 space-y-2 text-xs">
                  <div className="font-medium text-neutral-700">{t.auth.devTokenNote}</div>
                  <div className="font-mono break-all bg-white border border-neutral-200 rounded-lg p-2 select-all">
                    {devToken}
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    className="w-full"
                    onClick={() => {
                      setMode('reset')
                      clearFeedback()
                    }}
                  >
                    {t.auth.useToken}
                  </Button>
                </div>
              )}

              {mode === 'register' && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-neutral-700">{t.auth.fullName}</label>
                  <Input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Alex Morgan"
                    autoComplete="name"
                  />
                </div>
              )}

              {(mode === 'login' || mode === 'register' || mode === 'forgot') && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-neutral-700">{t.auth.email}</label>
                  <Input
                    required
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@domain.com"
                    autoComplete="email"
                  />
                </div>
              )}

              {mode === 'reset' && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-neutral-700">{t.auth.resetToken}</label>
                  <Input
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    placeholder="Paste recovery token"
                    className="font-mono text-xs"
                  />
                </div>
              )}

              {(mode === 'login' || mode === 'register' || mode === 'reset') && (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-medium text-neutral-700">
                      {mode === 'reset' ? t.auth.newPassword : t.auth.password}
                    </label>
                    {mode === 'login' && (
                      <button
                        type="button"
                        onClick={() => {
                          setMode('forgot')
                          clearFeedback()
                        }}
                        className="text-xs text-neutral-500 hover:text-black cursor-pointer"
                      >
                        {t.auth.forgotPassword}?
                      </button>
                    )}
                  </div>
                  <Input
                    required
                    type="password"
                    minLength={mode === 'login' ? 1 : 8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  />
                </div>
              )}

              <Button type="submit" size="lg" loading={loading} className="w-full">
                {mode === 'login' && t.auth.signIn}
                {mode === 'register' && t.auth.createAccount}
                {mode === 'forgot' && t.auth.sendRecovery}
                {mode === 'reset' && t.auth.resetPassword}
              </Button>
            </form>
          </Card>

          <div className="mt-5 text-center text-xs text-neutral-600">
            {mode === 'login' && (
              <>
                {t.auth.noAccount}{' '}
                <button
                  onClick={() => {
                    setMode('register')
                    clearFeedback()
                  }}
                  className="font-semibold text-black hover:underline cursor-pointer"
                >
                  {t.auth.createAccount}
                </button>
              </>
            )}
            {mode === 'register' && (
              <>
                {t.auth.haveAccount}{' '}
                <button
                  onClick={() => {
                    setMode('login')
                    clearFeedback()
                  }}
                  className="font-semibold text-black hover:underline cursor-pointer"
                >
                  {t.auth.signIn}
                </button>
              </>
            )}
            {(mode === 'forgot' || mode === 'reset') && (
              <button
                onClick={() => {
                  setMode('login')
                  clearFeedback()
                }}
                className="font-semibold text-black hover:underline cursor-pointer"
              >
                {t.auth.backToLogin}
              </button>
            )}
          </div>
        </div>

        <div className="text-center text-[11px] text-neutral-400">
          © {new Date().getFullYear()} {t.brand} · Apache 2.0 / MIT Self-Hosted AI Stack
        </div>
      </div>
    </div>
  )
}
