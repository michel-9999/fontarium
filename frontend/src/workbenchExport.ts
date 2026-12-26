import { api } from './api'
import { cssName, mediaUrl, type Study } from './workbenchModel'
import type { Family } from './types'

function save(blob:Blob, filename:string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.download = filename
  link.href = url
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}

async function inline(url:string) {
  const response = await fetch(url, { credentials: 'same-origin' })
  if (!response.ok) throw new Error('An export asset is unavailable. Check your session and font permissions.')
  const blob = await response.blob()
  return new Promise<string>((resolve,reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('An export asset could not be read.'))
    reader.onload = () => resolve(String(reader.result))
    reader.readAsDataURL(blob)
  })
}

/** Normalize backgrounds to a bounded, inert bitmap before saving or exporting. */
export async function readBackground(file:File):Promise<string> {
  if (!/^image\/(?:png|jpeg|webp)$/.test(file.type) || file.size>24*1024*1024) throw new Error('Choose a JPG, PNG or WebP under 24 MiB.')
  const url = URL.createObjectURL(file)
  try {
    const image = new Image()
    image.src = url
    await image.decode()
    if (image.width*image.height > 64e6) throw new Error('Background exceeds 64 megapixels.')
    const ratio = Math.min(1,1920/Math.max(image.width,image.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1,Math.round(image.width*ratio))
    canvas.height = Math.max(1,Math.round(image.height*ratio))
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Canvas unavailable in this browser.')
    ctx.drawImage(image,0,0,canvas.width,canvas.height)
    return canvas.toDataURL('image/webp',.90)
  } finally { URL.revokeObjectURL(url) }
}

async function raster(svg:Blob) {
  const image = new Image()
  const url = URL.createObjectURL(svg)
  try {
    image.src = url
    await image.decode()
    const canvas = document.createElement('canvas')
    canvas.width = 1920
    canvas.height = 1080
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Canvas unavailable in this browser.')
    ctx.drawImage(image,0,0)
    return await new Promise<Blob>((resolve,reject) => {
      canvas.toBlob(png => png ? resolve(png) : reject(new Error('This browser could not export the PNG.')), 'image/png')
    })
  } finally { URL.revokeObjectURL(url) }
}

export async function exportStudy(node:SVGSVGElement, data:Study, type:'svg'|'png', filename:string) {
  // Clone the exact positioned lines. The temporary raster input carries private
  // font data in memory only. A saved SVG always has editable text and no font.
  const svg = node.cloneNode(true) as SVGSVGElement
  svg.setAttribute('width','1920')
  svg.setAttribute('height','1080')
  svg.removeAttribute('class')
  svg.querySelectorAll('[data-helper]').forEach(item => item.remove())
  const image = svg.querySelector('image')
  if (image) image.setAttribute('href', data.art === 'custom' ? data.custom : await inline(mediaUrl))
  const css = new Map<number,string>()
  for (const [i, layer] of data.layers.entries()) {
    const group = svg.querySelector<SVGGElement>('[data-layer="'+i+'"]')
    if (!layer.text.trim()) { group?.remove(); continue }
    if (!group) throw new Error('A preview is still being prepared.')
    const fresh = await api<Family>('/fonts/'+layer.id+'?release_id='+layer.release)
    const face = fresh.faces.find(f=>f.id===layer.face)
    if (!fresh.permissions.export || !face?.preview?.startsWith('/api/v1/faces/')) throw new Error('Check export rights in the License tab for '+fresh.name+'.')
    if (type === 'svg') {
      group.style.fontFamily = cssName(fresh.original_name || fresh.name)
      group.style.fontWeight = String(layer.type.axes.wght ?? face.weight)
    } else {
      const identifier = 'Specimen'+face.id
      group.style.fontFamily = identifier
      if (!css.has(face.id)) {
        const axis = face.axes.find(a=>a.tag==='wght')
        const weight = axis ? axis.min+' '+axis.max : face.weight
        const url = await inline(face.preview)
        css.set(face.id, '@font-face{font-family:'+identifier+';font-weight:'+weight+';font-style:'+
          (face.italic?'italic':'normal')+';src:url("'+url+'")}')
      }
    }
  }
  if (css.size) {
    const style = document.createElementNS('http://www.w3.org/2000/svg','style')
    style.textContent = [...css.values()].join('\n')
    svg.prepend(style)
  }
  const blob = new Blob([new XMLSerializer().serializeToString(svg)], { type:'image/svg+xml;charset=utf-8' })
  const safe = filename.replace(/[^\p{L}\p{N}_ -]/gu,'').trim().slice(0,72) || 'Fontarium'
  save(type==='png' ? await raster(blob) : blob, safe+'.'+type)
}
