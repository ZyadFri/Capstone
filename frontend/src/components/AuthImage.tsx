import { useEffect, useState } from 'react'
import { fetchAuthenticatedBlob } from '../services/download'

export default function AuthImage({ src, alt, className, onError }: { src?: string | null; alt: string; className?: string; onError?: () => void }) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    let current: string | null = null
    if (!src) return
    fetchAuthenticatedBlob(src).then((blob) => {
      if (!active) return
      current = URL.createObjectURL(blob)
      setObjectUrl(current)
    }).catch(() => onError?.())
    return () => { active = false; if (current) URL.revokeObjectURL(current) }
  }, [src, onError])
  return objectUrl ? <img src={objectUrl} alt={alt} className={className} /> : null
}
