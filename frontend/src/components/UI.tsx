import React from 'react'
import { Loader2, X } from 'lucide-react'

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'sm' | 'md' | 'lg'
  loading?: boolean
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  className = '',
  disabled,
  children,
  ...props
}: ButtonProps) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-all duration-150 cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-black focus-visible:ring-offset-2'

  const variants = {
    primary: 'bg-black text-white hover:bg-neutral-800 active:scale-[0.985] shadow-xs',
    secondary: 'bg-white text-black border border-neutral-200 hover:border-black hover:bg-neutral-50 active:scale-[0.985]',
    ghost: 'bg-transparent text-neutral-700 hover:text-black hover:bg-neutral-100',
    danger: 'bg-white text-black border border-neutral-300 hover:bg-black hover:text-white hover:border-black',
  }

  const sizes = {
    sm: 'px-3 py-1.5 text-xs',
    md: 'px-4 py-2.5 text-sm',
    lg: 'px-6 py-3.5 text-sm font-semibold',
  }

  return (
    <button className={`${base} ${variants[variant]} ${sizes[size]} ${className}`} disabled={disabled || loading} {...props}>
      {loading && <Loader2 className="h-4 w-4 animate-spin shrink-0" />}
      {children}
    </button>
  )
}

export function Card({ className = '', children }: { className?: string; children: React.ReactNode }) {
  return (
    <div className={`bg-white border border-neutral-200 rounded-2xl shadow-[0_1px_2px_rgba(0,0,0,0.03)] ${className}`}>
      {children}
    </div>
  )
}

export function Badge({
  variant = 'neutral',
  className = '',
  children,
}: {
  variant?: 'solid' | 'neutral' | 'outline' | 'subtle'
  className?: string
  children: React.ReactNode
}) {
  const styles = {
    solid: 'bg-black text-white border border-black',
    neutral: 'bg-neutral-100 text-neutral-800 border border-neutral-200',
    outline: 'bg-white text-neutral-700 border border-neutral-300',
    subtle: 'bg-neutral-50 text-neutral-600 border border-neutral-200',
  }
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${styles[variant]} ${className}`}>
      {children}
    </span>
  )
}

export function Input({ className = '', ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={`w-full rounded-xl border border-neutral-200 bg-white px-3.5 py-2.5 text-sm text-black placeholder:text-neutral-400 transition-colors focus:border-black focus:outline-none focus:ring-1 focus:ring-black ${className}`}
      {...props}
    />
  )
}

export function Textarea({ className = '', ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={`w-full rounded-xl border border-neutral-200 bg-white px-3.5 py-2.5 text-sm text-black placeholder:text-neutral-400 transition-colors focus:border-black focus:outline-none focus:ring-1 focus:ring-black resize-y ${className}`}
      {...props}
    />
  )
}

export function Select({ className = '', children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={`w-full rounded-xl border border-neutral-200 bg-white px-3.5 py-2.5 text-sm text-black transition-colors focus:border-black focus:outline-none focus:ring-1 focus:ring-black cursor-pointer ${className}`}
      {...props}
    >
      {children}
    </select>
  )
}

export function Modal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean
  title: string
  onClose: () => void
  children: React.ReactNode
}) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 backdrop-blur-[2px] p-4 vf-fade-in">
      <div className="w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-6 shadow-xl">
        <div className="mb-4 flex items-center justify-between gap-4">
          <h3 className="text-base font-semibold tracking-tight">{title}</h3>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-neutral-500 hover:bg-neutral-100 hover:text-black cursor-pointer transition-colors"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function Alert({
  variant = 'error',
  className = '',
  children,
}: {
  variant?: 'error' | 'info' | 'success'
  className?: string
  children: React.ReactNode
}) {
  const styles = {
    error: 'bg-neutral-950 text-white border-neutral-900',
    info: 'bg-neutral-50 text-neutral-800 border-neutral-200',
    success: 'bg-white text-black border-black',
  }
  return <div className={`rounded-xl border px-4 py-3 text-sm ${styles[variant]} ${className}`}>{children}</div>
}

export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <div
      style={{ width: size, height: size }}
      className="flex shrink-0 items-center justify-center rounded-lg bg-black text-white"
    >
      <svg viewBox="0 0 24 24" className="h-4/6 w-4/6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
        <line x1="5" y1="9" x2="5" y2="15" />
        <line x1="9" y1="5" x2="9" y2="19" />
        <line x1="13" y1="8" x2="13" y2="16" />
        <line x1="17" y1="4" x2="17" y2="20" />
        <line x1="20" y1="10" x2="20" y2="14" />
      </svg>
    </div>
  )
}
