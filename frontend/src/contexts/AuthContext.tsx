import React, { createContext, useContext, useEffect, useState } from 'react'
import { apiFetch, getStoredToken, setStoredToken, User } from '../api/client'
import { useI18n } from './I18nContext'

interface AuthCtx {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, full_name: string, password: string, preferred_language: 'en' | 'ar') => Promise<void>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
  setTokenAndUser: (token: string, user?: User) => Promise<void>
}

const Context = createContext<AuthCtx | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const { setLang } = useI18n()

  const refreshUser = async () => {
    const token = getStoredToken()
    if (!token) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const me = await apiFetch<User>('/api/auth/me')
      setUser(me)
    } catch {
      setStoredToken(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refreshUser()
    const onUnauth = () => {
      setStoredToken(null)
      setUser(null)
    }
    window.addEventListener('voxforge:unauthorized', onUnauth)
    return () => window.removeEventListener('voxforge:unauthorized', onUnauth)
  }, [])

  const login = async (email: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: User }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    })
    setStoredToken(res.access_token)
    setUser(res.user)
    if (res.user.preferred_language) setLang(res.user.preferred_language)
  }

  const register = async (email: string, full_name: string, password: string, preferred_language: 'en' | 'ar') => {
    const res = await apiFetch<{ access_token: string; user: User }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, full_name, password, preferred_language }),
    })
    setStoredToken(res.access_token)
    setUser(res.user)
  }

  const logout = async () => {
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' })
    } catch {
      // ignore
    }
    setStoredToken(null)
    setUser(null)
  }

  const setTokenAndUser = async (token: string, nextUser?: User) => {
    setStoredToken(token)
    if (nextUser) setUser(nextUser)
    else await refreshUser()
  }

  return (
    <Context.Provider value={{ user, loading, login, register, logout, refreshUser, setTokenAndUser }}>
      {children}
    </Context.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(Context)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
