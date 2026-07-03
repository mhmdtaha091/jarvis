import { useEffect, useState } from 'react'

interface NetworkStatus {
  hostname: string
  local_ips: string[]
  port: number
  lan_urls: string[]
}

interface Props {
  className?: string
}

/**
 * Shows the local network URL for phone access.
 * Renders the first LAN URL if available, with a QR-like hint for pairing.
 */
export default function LocalNetworkInfo({ className = '' }: Props) {
  const [network, setNetwork] = useState<NetworkStatus | null>(null)
  const [showQR, setShowQR] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    const fetchNetwork = async () => {
      try {
        const base = (window as any).jarvisAPI?.getApiBaseUrl?.() || ''
        const resp = await fetch(`${base}/api/network/status`)
        if (resp.ok) {
          setNetwork(await resp.json())
        }
      } catch {
        // Silently fail — LAN info is non-critical
      }
    }

    fetchNetwork()
  }, [])

  const copyUrl = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // Fallback
      const input = document.createElement('input')
      input.value = url
      document.body.appendChild(input)
      input.select()
      document.execCommand('copy')
      document.body.removeChild(input)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }

  if (!network || network.local_ips.length === 0) {
    return null
  }

  const primaryUrl = network.lan_urls[0]

  return (
    <div className={`text-xs text-white/60 ${className}`}>
      <button
        onClick={() => setShowQR(!showQR)}
        className="flex items-center gap-1.5 hover:text-white/90 transition-colors"
        title="Phone access — tap to expand"
      >
        <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 18h.01M8 21h8a2 2 0 002-2V5a2 2 0 00-2-2H8a2 2 0 00-2 2v14a2 2 0 002 2z" />
        </svg>
        Phone Access
      </button>

      {showQR && (
        <div className="mt-2 p-3 rounded-lg bg-white/5 border border-white/10 space-y-2">
          <p className="text-white/70">Scan or open on your phone (same WiFi):</p>
          <div className="flex items-center gap-2">
            <code className="flex-1 text-[10px] bg-black/30 px-2 py-1.5 rounded break-all text-cyan-400">
              {primaryUrl}
            </code>
            <button
              onClick={() => copyUrl(primaryUrl)}
              className="px-2 py-1 text-[10px] bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-400 rounded transition-colors"
            >
              {copied ? '✓ Copied' : 'Copy'}
            </button>
          </div>
          <p className="text-white/40 text-[10px]">
            ⚠️ Anyone on your WiFi can access Jarvis in LAN mode
          </p>
        </div>
      )}
    </div>
  )
}
