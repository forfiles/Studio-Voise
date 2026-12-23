import React from 'react'
import { CheckCircle2, Loader2, AlertCircle } from 'lucide-react'
import { Job } from '../api/client'

interface JobProgressProps {
  job: Job
  title?: string
}

export function JobProgress({ job, title }: JobProgressProps) {
  const pct = Math.max(0, Math.min(100, Math.round(job.progress || 0)))
  const isDone = job.status === 'completed'
  const isFailed = job.status === 'failed'

  return (
    <div className="rounded-2xl border border-neutral-200 bg-white p-5 space-y-3 vf-fade-in">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          {isDone ? (
            <CheckCircle2 className="h-5 w-5 text-black shrink-0" />
          ) : isFailed ? (
            <AlertCircle className="h-5 w-5 text-black shrink-0" />
          ) : (
            <Loader2 className="h-5 w-5 text-black animate-spin shrink-0" />
          )}
          <div className="min-w-0">
            <div className="text-sm font-semibold truncate">{title || job.stage}</div>
            <div className="text-xs text-neutral-500 truncate">{job.message || job.stage}</div>
          </div>
        </div>
        <span className="text-sm font-mono font-semibold shrink-0">{pct}%</span>
      </div>

      <div className="h-2 w-full overflow-hidden rounded-full bg-neutral-100">
        <div
          className="h-full rounded-full bg-black transition-all duration-300 ease-out"
          style={{ width: `${pct}%` }}
        />
      </div>

      {isFailed && job.error_message && (
        <div className="rounded-xl bg-neutral-950 px-3.5 py-2.5 text-xs text-white">{job.error_message}</div>
      )}
    </div>
  )
}
