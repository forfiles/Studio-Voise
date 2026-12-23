import React, { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import {
  AudioLines,
  Globe,
  History,
  LayoutDashboard,
  Library,
  LogOut,
  Menu,
  Mic,
  Settings,
  ShieldCheck,
  X,
} from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { useI18n } from '../contexts/I18nContext'
import { Badge, LogoMark } from './UI'

export function Layout() {
  const { user, logout } = useAuth()
  const { t, lang, toggleLang } = useI18n()
  const [mobileOpen, setMobileOpen] = useState(false)

  const navItems = [
    { to: '/', label: t.nav.dashboard, icon: LayoutDashboard, end: true },
    { to: '/clone', label: t.nav.clone, icon: Mic },
    { to: '/studio', label: t.nav.studio, icon: AudioLines },
    { to: '/library', label: t.nav.library, icon: Library },
    { to: '/history', label: t.nav.history, icon: History },
    { to: '/settings', label: t.nav.settings, icon: Settings },
  ]

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white">
      <div>
        {/* Brand */}
        <div className="flex items-center justify-between px-5 py-5 border-b border-neutral-100">
          <div className="flex items-center gap-2.5">
            <LogoMark size={30} />
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight">{t.brand}</div>
              <div className="text-[11px] text-neutral-500">{t.selfHostedBadge}</div>
            </div>
          </div>
          <button
            onClick={() => setMobileOpen(false)}
            className="lg:hidden rounded-lg p-1.5 text-neutral-500 hover:bg-neutral-100 hover:text-black"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Navigation */}
        <nav className="space-y-1 p-3">
          {navItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all duration-150 ${
                  isActive
                    ? 'bg-black text-white shadow-xs'
                    : 'text-neutral-600 hover:bg-neutral-100 hover:text-black'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate">{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      {/* Bottom section */}
      <div className="border-t border-neutral-100 p-4 space-y-3">
        <div className="flex items-center gap-2 rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2">
          <ShieldCheck className="h-4 w-4 shrink-0 text-black" />
          <span className="text-[11px] font-medium text-neutral-700 leading-tight">{t.selfHostedBadge}</span>
        </div>

        <button
          onClick={toggleLang}
          className="flex w-full items-center justify-between rounded-xl border border-neutral-200 bg-white px-3 py-2 text-xs font-medium text-neutral-700 hover:border-black hover:text-black transition-colors cursor-pointer"
        >
          <span className="flex items-center gap-2">
            <Globe className="h-3.5 w-3.5" />
            {lang === 'en' ? 'العربية (RTL)' : 'English (LTR)'}
          </span>
          <Badge variant="neutral">{lang.toUpperCase()}</Badge>
        </button>

        {user && (
          <div className="flex items-center justify-between gap-2 pt-1">
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-black">{user.full_name}</div>
              <div className="truncate text-[11px] text-neutral-500">{user.email}</div>
            </div>
            <button
              onClick={logout}
              title={t.nav.logout}
              className="rounded-lg p-2 text-neutral-500 hover:bg-neutral-100 hover:text-black transition-colors cursor-pointer shrink-0"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        )}
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-white text-black flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block lg:w-64 lg:shrink-0 border-e border-neutral-200 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="fixed inset-0 bg-black/30" onClick={() => setMobileOpen(false)} />
          <div className="relative z-50 w-72 max-w-[85vw] h-full border-e border-neutral-200 bg-white shadow-2xl">
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main content */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Mobile Header */}
        <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between border-b border-neutral-200 bg-white/95 backdrop-blur px-4 py-3">
          <div className="flex items-center gap-2.5">
            <LogoMark size={26} />
            <span className="text-sm font-bold tracking-tight">{t.brand}</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={toggleLang}
              className="rounded-lg border border-neutral-200 px-2.5 py-1.5 text-xs font-medium hover:border-black cursor-pointer"
            >
              {lang === 'en' ? 'ع' : 'EN'}
            </button>
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-2 hover:bg-neutral-100 cursor-pointer"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
          </div>
        </header>

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 max-w-6xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
