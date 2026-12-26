import { ref, watch, type CSSProperties } from 'vue'
import { loadFont, releaseFont } from './api'
import type { DetailedFace, Face } from './types'

export type TypeSettings = {
  axes: Record<string, number>
  features: Record<string, number>
}

export function initialType(face?: Face): TypeSettings {
  return { axes: Object.fromEntries((face?.axes ?? []).map(axis => [axis.tag, axis.default])), features: {} }
}

/** Only interpolate four-byte feature/axis identifiers, never names from metadata. */
export function tagValues(record: Record<string, number>): string {
  return Object.entries(record)
    .filter(([tag, value]) => /^[A-Za-z0-9 ]{4}$/.test(tag) && Number.isFinite(value))
    .map(([tag, value]) => '"' + tag + '" ' + value)
    .join(', ') || 'normal'
}

export function fontStyle(name: string, face: Face, settings: TypeSettings): CSSProperties {
  return {
    fontFamily: '"' + name + '"',
    fontWeight: face.weight,
    fontStyle: face.italic ? 'italic' : 'normal',
    fontVariationSettings: tagValues(settings.axes),
    fontFeatureSettings: tagValues(settings.features),
    fontOpticalSizing: 'none',
    fontSynthesis: 'none',
  }
}

export function useFace(get: () => Face | undefined) {
  const name = ref('')
  const problem = ref('')
  watch([() => get()?.id, () => get()?.preview], async (_, __, cleanup) => {
    name.value = ''
    problem.value = ''
    const face = get()
    if (!face) return
    if (!face.preview) {
      problem.value = 'Preview unavailable. Review the license and conversion permissions.'
      return
    }
    let valid = true
    cleanup(() => { valid = false; releaseFont(face) })
    try {
      const loaded = await loadFont(face)
      if (valid) name.value = loaded
    } catch (error) {
      if (valid) problem.value = error instanceof Error ? error.message : 'The browser could not load this font.'
    }
  }, { immediate: true })
  return { name, problem }
}

export function supports(face: DetailedFace, cp: number): boolean {
  return face.coverage.some(([start, end]) => cp >= start && cp <= end)
}

export function unsupported(face: DetailedFace | undefined, text: string): string {
  if (!face) return ''
  const missing = new Set<number>()
  for (const char of text) {
    const cp = char.codePointAt(0)!
    if ([9, 10, 13, 0xfe0e, 0xfe0f].includes(cp) || (cp >= 0x200b && cp <= 0x200f)) continue
    if (!supports(face, cp)) missing.add(cp)
    if (missing.size === 5) break
  }
  return [...missing].map(codepoint).join(', ')
}

export function codepoint(cp: number) {
  return 'U+' + cp.toString(16).toUpperCase().padStart(4, '0')
}

export function faceLabel(f: Face, faces: Face[]) {
  return faces.filter(item => item.style === f.style).length < 2
    ? f.style
    : f.style + ' · ' + f.format + ' · #' + f.id
}

export function dateLabel(iso: string) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function sizeLabel(bytes: number) {
  return bytes < 1024 ? bytes + ' B' : bytes < 1048576 ? Math.ceil(bytes / 1024) + ' KiB' : (bytes / 1048576).toFixed(2) + ' MiB'
}

/** A NAS accessed over plain LAN HTTP may lack the async clipboard API. */
export async function toClipboard(value: string) {
  if (navigator.clipboard?.writeText) {
    try { await navigator.clipboard.writeText(value); return } catch { /* use local selection */ }
  }
  const field = document.createElement('textarea')
  field.value = value
  field.style.position = 'fixed'
  field.style.inset = '0 auto auto -100vw'
  const host = document.querySelector('dialog[open]') || document.body
  host.append(field)
  field.select()
  try {
    if (!document.execCommand('copy')) throw new Error('Clipboard access denied. Select the text and copy it manually.')
  } finally { field.remove() }
}
