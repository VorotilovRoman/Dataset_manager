import { useEffect, useState } from 'react'
import { AlertCircle, Image as ImageIcon } from 'lucide-react'
import { assetBinary } from '../api/assets'
import type { Asset } from '../types/assets'

export default function AssetPreview({ token, asset }: { token: string; asset: Asset }) {
  const [url, setUrl] = useState<string | null>(null)
  const [failure, setFailure] = useState(false)
  useEffect(() => {
    const abort = new AbortController()
    let blobUrl: string | null = null
    setUrl(null)
    setFailure(false)
    assetBinary(token, asset.id, 'thumbnail', abort.signal)
      .then(blob => {
        if (abort.signal.aborted) return
        blobUrl = URL.createObjectURL(blob)
        setUrl(blobUrl)
      })
      .catch(() => { if (!abort.signal.aborted) setFailure(true) })
    return () => {
      abort.abort()
      if (blobUrl) URL.revokeObjectURL(blobUrl)
    }
  }, [token, asset.id])

  return url ? <img src={url} alt="" loading="lazy" draggable={false} />
    : <span className="gallery-placeholder" aria-label={failure ? 'Превью недоступно' : 'Загрузка превью'}>
      {failure ? <AlertCircle size={24}/> : <ImageIcon size={28}/>}
    </span>
}
