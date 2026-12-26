import { ref } from 'vue'
import type { Face } from './types'
export const toast = ref<{ message: string; error: boolean } | null>(null)
let timer: ReturnType<typeof setTimeout>
export function notify(message: string, error = false) {
  clearTimeout(timer)
  toast.value = { message, error }
  timer = setTimeout(() => (toast.value = null), error ? 8500 : 4000)
}
export function report(error: unknown) {
  notify(error instanceof Error ? error.message : String(error), true)
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function api<T = void>(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const headers: Record<string, string> = { 'X-Fontarium': '1' }
  const multipart = body instanceof FormData
  if (!multipart && body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch('/api/v1' + path, {
    method,
    headers,
    credentials: 'same-origin',
    body: multipart ? body : JSON.stringify(body),
    signal,
  })
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && !['/auth/me', '/auth/login'].includes(path))
      window.dispatchEvent(new Event('session-ended'))
    const msg =
      typeof data?.detail === 'string'
        ? data.detail
        : Array.isArray(data?.detail)
          ? data.detail[0]?.msg
          : null
    throw new ApiError(response.status, msg || response.statusText || 'Request failed')
  }
  return data as T
}

// Limit outstanding font work and drop abandoned requests while scrolling.
type PreviewEntry = {
  face: Face
  refCount: number
  promise: Promise<string>
  controller: AbortController
  font?: FontFace
}
const previews = new Map<string, PreviewEntry>()
const waiting: (() => void)[] = []
let inFlight = 0,
  seq = 0
function pump() {
  while (inFlight < 5 && waiting.length) waiting.shift()?.()
}
function discard(key: string, entry: PreviewEntry) {
  if (previews.get(key) === entry) previews.delete(key)
  entry.controller.abort()
  if (entry.font) document.fonts.delete(entry.font)
}
export function clearFonts() {
  for (const [k, e] of previews) discard(k, e)
}
export function loadFont(face: Face): Promise<string> {
  const key = face.preview
  if (!key || !key.startsWith('/api/v1/faces/'))
    return Promise.reject(new Error('Preview permission is required for this font.'))
  const hit = previews.get(key)
  if (hit) {
    hit.refCount++
    previews.delete(key)
    previews.set(key, hit)
    return hit.promise
  }
  const controller = new AbortController()
  const run = async () => {
    controller.signal.throwIfAborted()
    const resp = await fetch(key, { signal: controller.signal, credentials: 'same-origin' })
    if (!resp.ok) {
      if (resp.status === 401) window.dispatchEvent(new Event('session-ended'))
      const data = await resp.json().catch(() => null)
      throw new ApiError(resp.status, data?.detail || 'Preview unavailable')
    }
    const axis = face.axes.find((a) => a.tag === 'wght')
    const font = new FontFace('ff_' + face.id + '_' + ++seq, await resp.arrayBuffer(), {
      style: face.italic ? 'italic' : 'normal',
      weight: axis ? axis.min + ' ' + axis.max : String(Math.max(1, Math.min(1000, face.weight || 400))),
    })
    await font.load()
    controller.signal.throwIfAborted()
    document.fonts.add(font)
    entry.font = font
    return font.family
  }
  const promise = new Promise<string>((resolve, reject) => {
    waiting.push(() => {
      inFlight++
      run()
        .then(resolve, reject)
        .finally(() => {
          inFlight--
          pump()
        })
    })
  })
  const entry: PreviewEntry = { face, refCount: 1, promise, controller }
  previews.set(key, entry)
  promise.catch(() => discard(key, entry))
  pump()
  return promise
}
export function releaseFont(face: Face) {
  if (!face.preview) return
  const entry = previews.get(face.preview)
  if (entry && --entry.refCount <= 0 && !entry.font) discard(face.preview, entry)
  for (const [k, e] of previews) {
    if (previews.size <= 40) break
    if (e.refCount <= 0) discard(k, e)
  }
}
export function clearFont(face: Face) {
  for (const [k, e] of previews) if (e.face.id === face.id) discard(k, e)
}
