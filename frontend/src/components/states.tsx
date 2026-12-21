import { cn } from 'cn'
import { Info, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { ApiError, messageOf } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

export function PageTitle({ children, className }: { children: ReactNode; className?: string }) {
  return <h1 className={cn('text-3xl font-wide sm:text-4xl', className)}>{children}</h1>
}

export function EmptyState({
  title, children, action,
}: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-xl bg-turmeric-soft px-6 py-10">
      <h2 className="text-xl font-bold">{title}</h2>
      {children && <div className="mt-1 max-w-prose">{children}</div>}
      {action && <div className="mt-5 flex flex-wrap gap-3">{action}</div>}
    </div>
  )
}

export function ErrorState({
  error, onRetry, action, title = "That didn't load",
}: { error: unknown; title?: string; onRetry?: () => void; action?: ReactNode }) {
  const missing = error instanceof ApiError && error.status === 404
  return (
    <div role="alert" className="rounded-xl border px-6 py-10">
      <h2 className="text-xl font-bold">{missing ? "We couldn't find that" : title}</h2>
      <p className="mt-1">{messageOf(error)}</p>
      <div className="mt-5 flex flex-wrap gap-3">
        {!missing && onRetry && <Button onClick={onRetry}>Try again</Button>}
        {action}
      </div>
    </div>
  )
}

export function Notice({
  tone = 'info', children, className, live,
}: { tone?: 'info' | 'danger'; children: ReactNode; className?: string; live?: boolean }) {
  const Icon = tone === 'danger' ? TriangleAlert : Info
  return (
    <div
      role={live ? (tone === 'danger' ? 'alert' : 'status') : undefined}
      className={cn(
        'flex gap-2.5 rounded-lg px-3.5 py-3',
        tone === 'danger' ? 'bg-unsafe-soft text-unsafe' : 'bg-turmeric-soft',
        className,
      )}
    >
      <Icon className="mt-0.5 size-5 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

export function Loading({ rows = 4, label }: { rows?: number; label: string }) {
  return (
    <div role="status" className="space-y-4">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, row) => (
        <div key={row} className="space-y-2.5 border-b pb-5">
          <Skeleton className="h-5 w-2/5" />
          <Skeleton className="h-4 w-4/5" />
          <Skeleton className="h-4 w-1/3" />
        </div>
      ))}
    </div>
  )
}
