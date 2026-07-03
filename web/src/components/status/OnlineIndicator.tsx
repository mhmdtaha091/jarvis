import { useEffect, useState } from 'react'

interface HealthStatus {
  status: string
  ollama: boolean
  internet: boolean
  providers: Record<string, boolean>
}

interface Props {
  className?: string
}

/**
 * A small colored dot showing:
 * - Green: Backend + Ollama OK (core works, internet irrelevant)
 * - Yellow: Backend OK, Ollama down
 * - Red: Backend unreachable
 */
export default function OnlineIndicator({ className = '' }: Props) {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    const check = async () => {
      try {
        const base = (window as any).jarvisAPI?.getApiBaseUrl?.() || ''
        const resp = await fetch(`${base}/api/health`)
        if (resp.ok) {
          setHealth(await resp.json())
          setError(false)
        } else {
          setError(true)
        }
      } catch {
        setError(true)
      }
    }

    check()
    const interval = setInterval(check, 30000)
    return () => clearInterval(interval)
  }, [])

  let color: string
  let tooltip: string

  if (error || !health) {
    color = 'bg-red-500'
    tooltip = 'Backend unreachable'
  } else if (!health.ollama) {
    color = 'bg-yellow-500'
    tooltip = 'Backend OK — Ollama not running'
  } else {
    color = 'bg-green-500'
    tooltip = `All systems go${!health.internet ? ' (offline — local only)' : ''}`
  }

  return (
    <span
      className={`inline-block w-2.5 h-2.5 rounded-full ${color} ring-1 ring-white/20 ${className}`}
      title={tooltip}
    />
  )
}
