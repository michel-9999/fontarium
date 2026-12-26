import { initialType, tagValues, type TypeSettings } from './studio'
import type { DetailedFace, Family } from './types'

export type Mode = 'title' | 'pair' | 'compare'
export type Index = 0 | 1
export const IDS: Index[] = [0,1]
export const modeNames = { title: ['Title','Subtitle'], pair: ['Heading','Body'], compare: ['Left','Right'] }
export interface Layer {
  id: number
  release: number
  face: number
  text: string
  alignment: 'left'|'center'|'right'
  transform: 'none'|'uppercase'|'lowercase'
  size: number
  tracking: number
  spacing: number
  leading: number
  y: number
  color: string
  outline: number
  shadow: number
  gradient: boolean
  end: string
  type: TypeSettings
}
export interface Study {
  schema: 1
  mode: Mode
  sync: boolean
  bg: string
  art: 'snow'|'custom'|'solid'
  custom: string
  layers: [Layer, Layer]
}
export const swatches = ['#fff3da','#ffffff','#94c4f1','#f2adbd','#f5ba65','#182138']
export const mediaUrl = '/static/alpine.png'
export function setup(mode: Mode = 'title'): Study {
  const title = mode === 'title'
  const sample = 'In the morning, the roofs were gone. Only a narrow curl of smoke marked the bakery at the turn of the road. Una fastened her coat and stepped out into the snow.'
  function layer(second: boolean): Layer {
    const v: Layer = {
      id: 0, release: 0, face: 0,
      text: second ? 'Beneath the snow' : 'Alpine', size: second ? 15 : 106,
      alignment:'center', transform: second ? 'uppercase' : 'none',
      tracking:second ? 4 : 6, spacing:0, leading:1.2, y:second ? 230 : 187,
      color:'#fff3da', outline:0, shadow:0, gradient:false, end:'#f2adbd',
      type: initialType(),
    }
    if (mode === 'pair') {
      v.text = second ? sample : 'The first snowfall'
      v.size = second ? 24 : 62
      v.alignment = 'left'; v.transform = 'none'; v.leading = 1.52
      v.y = second ? 192 : 118; v.color = '#221b25'; v.tracking = 0
    }
    if (mode === 'compare') {
      v.text = 'Midnight\nAa & Gg\n123456'
      v.size = 55; v.transform = 'none'; v.y = 154; v.tracking = 0; v.leading = 1.6
    }
    return v
  }
  return {
    schema:1, mode, sync: mode === 'compare', bg:mode === 'pair' ? '#f6eddb' : '#1c202b',
    art:title?'snow':'solid', custom:'', layers:[layer(false), layer(true)],
  }
}

export function assignFace(layer:Layer,family:Family,face:DetailedFace) {
  layer.id = family.id
  layer.release = family.release_id
  layer.face = face.id
  layer.type = initialType(face)
}

export function copySettings(source:Layer, target:Layer) {
  const { text, alignment, transform, size, tracking, spacing, leading, y, color, outline, shadow, gradient, end } = source
  Object.assign(target, { text, alignment, transform, size, tracking, spacing, leading, y, color, outline, shadow, gradient, end })
}
export function displayedText(layer:Layer) {
  if (layer.transform === 'uppercase') return layer.text.toUpperCase()
  if (layer.transform === 'lowercase') return layer.text.toLowerCase()
  return layer.text
}

const isColor = (value:unknown):value is string => typeof value === 'string' && /^#[\da-f]{6}$/i.test(value)
function check(value:unknown): asserts value {
  if (!value) throw new Error('Unsupported or damaged workbench preset.')
}
function bounded(x:number, lo:number, hi:number) {
  return Number.isFinite(x) && x >= lo && x <= hi
}
export function readStudy(payload:unknown): Study {
  // Presets can be written directly over the API, so never allow arbitrary image URLs or CSS.
  const data = JSON.parse(JSON.stringify(payload)) as Study
  check(data && data.schema === 1 && ['title','pair','compare'].includes(data.mode))
  check(['snow','solid','custom'].includes(data.art) && isColor(data.bg))
  check(typeof data.custom === 'string' && (!data.custom || /^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+=*$/.test(data.custom)))
  check(data.art !== 'custom' || data.custom)
  check(typeof data.sync === 'boolean' && Array.isArray(data.layers) && data.layers.length === 2)
  for (const layer of data.layers) {
    check([layer.id,layer.release,layer.face].every(n=>Number.isSafeInteger(n) && n>0))
    check(typeof layer.text === 'string' && layer.text.length<=1500)
    check(['left','center','right'].includes(layer.alignment) && ['none','uppercase','lowercase'].includes(layer.transform))
    check(bounded(layer.size,8,190) && bounded(layer.tracking,-8,32) && bounded(layer.spacing,-6,42))
    check(bounded(layer.leading,0.6,3) && bounded(layer.y,0,456) && isColor(layer.color) && isColor(layer.end))
    check(bounded(layer.outline,0,8) && bounded(layer.shadow,0,24) && typeof layer.gradient==='boolean')
    check(layer.type && typeof layer.type==='object' && layer.type.axes && layer.type.features)
    for (const values of [layer.type.axes,layer.type.features]) {
      check(typeof values==='object' && Object.entries(values).every(([key,v])=>/^[\w ]{4}$/.test(key) && Number.isFinite(v)))
    }
  }
  return data
}

export function linesFor(text:string, maxWidth:number, measure:(line:string)=>number) {
  const out:string[] = []
  for (const p of text.replaceAll('\r','').split('\n')) {
    if (measure(p)<=maxWidth) { out.push(p); continue }
    let line=''
    for (const word of p.split(/(\s+)/u)) {
      if (!word) continue
      if (line && measure(line+word)>maxWidth) {
        out.push(line.trimEnd()); line=''
      }
      if (!line && !word.trim()) continue
      if (measure(word) <= maxWidth) line += word
      else {
        for (const character of Array.from(word)) {
          if (line && measure(line+character)>maxWidth) {out.push(line);line=''}
          line += character
        }
      }
    }
    if (line || !p.trim()) out.push(line)
  }
  return out
}

export function cssName(name:string) {
  return '"' + name.replace(/[\p{Cc}"\\<>]/gu, c => '\\' + c.codePointAt(0)!.toString(16) + ' ') + '"'
}

export function portableCss(family:Family, face:DetailedFace, layer:Layer) {
  const name = cssName(family.original_name || family.name)
  const filename = family.files.find(f=>f.id===face.file_id)?.name.split(/[\\/]/).pop() || 'font'
  const source = cssName('./fonts/' + encodeURIComponent(filename))
  const axis = face.axes.find(a=>a.tag==='wght')
  const weight = axis ? axis.min+' '+axis.max : face.weight
  const style = face.italic ? 'italic' : 'normal'
  const lines = [
    '/* Supply a licensed, standalone web font at the relative URL. */',
    '@font-face {', '  font-family: '+ name + ';',
    '  src: url('+source+');',
    '  font-weight: '+weight+';', '  font-style: '+style+';', '  font-display: swap;', '}',
    '', '.specimen {', '  font-family: '+name+';', '  font-weight: '+(layer.type.axes.wght ?? face.weight)+';',
    '  font-style: '+style+';', '  font-synthesis: none;', '  font-size: '+layer.size+'px;',
    '  color: '+layer.color+';', '  line-height: '+layer.leading+';', '  text-align: '+layer.alignment+';',
    '  text-transform: '+layer.transform+';', '  letter-spacing: '+layer.tracking+'px;',
    '  word-spacing: '+layer.spacing+'px;', '  white-space: pre-wrap;',
    '  font-variation-settings: '+tagValues(layer.type.axes)+';',
    '  font-feature-settings: '+tagValues(layer.type.features)+';',
  ]
  if (layer.shadow) lines.push('  text-shadow: 0 2px '+layer.shadow+'px #0009;')
  if (layer.outline) lines.push('  -webkit-text-stroke: '+layer.outline+'px #151320;')
  if (layer.gradient) lines.push('  background: linear-gradient(90deg, '+layer.color+', '+layer.end+');','  background-clip: text;','  color: transparent;')
  return lines.concat('}').join('\n')
}
