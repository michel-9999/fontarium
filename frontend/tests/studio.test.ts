import { describe, expect, it } from 'vitest'
import { codepoint, initialType, tagValues, unsupported } from '../src/studio'
import { assignFace, copySettings, displayedText, linesFor, portableCss, readStudy, setup } from '../src/workbenchModel'
import type { Family, DetailedFace } from '../src/types'

const face = {
  id: 33, file_id: 1, axes: [{ tag: 'wght', default: 450, min: 100, max: 900 }], weight: 450,
  coverage: [[32,126],[0xe9,0xe9],[0x1f308,0x1f308]], italic: true,
} as DetailedFace
const family = {
  id: 4, name: 'Test specimen', original_name: 'Test "specimen"\n</style>', release_id: 19,
  files: [{ id: 1, name: '/private/fonts/example test.ttf' }],
} as Family

function sample() {
  const st = setup()
  for (const layer of st.layers) assignFace(layer, family, face)
  return st
}

describe('Studio and glyph coverage', () => {
  it('distinguishes supplementary characters and repeated missing glyphs', () => {
    expect(unsupported(face,'Xé🌈\nB')).toBe('')
    expect(unsupported(face,'𐍈ä𐍈')).toBe('U+10348, U+00E4')
    expect(codepoint(32)).toBe('U+0020')
  })
  it('uses the real axis default and whitelists CSS tags', () => {
    expect(initialType(face)).toEqual({ axes: { wght:450 }, features:{} })
    expect(tagValues({wght:700,'";/*':1,ital:Infinity})).toBe('"wght" 700')
  })
  it('copies synchronized typography and keeps independent face identities', () => {
    const [a,b]=sample().layers
    a.text='Alpine';a.transform='uppercase';a.tracking=4
    b.face=100
    copySettings(a,b)
    expect(displayedText(b)).toBe('ALPINE')
    expect(b.tracking).toBe(4)
    expect(b.face).toBe(100)
  })
  it('wraps on words and explicit newlines, preserving Unicode',()=>{
    expect(linesFor('The sky\n\n🌈abc',3,word=>[...word].length)).toEqual(['The','sky','','🌈ab','c'])
  })
  it('persists exact face and release references',()=>{
    const study=readStudy(sample())
    expect(study.layers[0]).toMatchObject({id:4,release:19,face:33})
  })
  it('keeps saved schema 1 titles and their built-in snow background', () => {
    const saved = sample()
    saved.layers[0].text = 'Existing title'
    const restored = readStudy(JSON.parse(JSON.stringify(saved)))
    expect(restored.art).toBe('snow')
    expect(restored.layers[0].text).toBe('Existing title')
    expect(restored.schema).toBe(1)
  })
  it('rejects external art and arbitrary CSS values in presets',()=>{
    const study=sample()
    expect(()=>readStudy({...study,custom:'https://example.com/image.jpg'})).toThrow()
    expect(()=>readStudy({...study,bg:'url(//example.com)'})).toThrow()
    study.layers[0].type.axes['<svg']=1
    expect(()=>readStudy(study)).toThrow()
  })
  it('emits portable CSS with safe names, local project paths, feature tags and actual style',()=>{
    const layer=sample().layers[0]
    layer.type.features={liga:0}
    const css=portableCss(family,face,layer)
    expect(css).toContain('./fonts/example%20test.ttf')
    expect(css).toContain('font-weight: 100 900')
    expect(css).toContain('font-style: italic')
    expect(css).toContain('font-feature-settings: "liga" 0')
    expect(css).not.toContain('/api/')
    expect(css).not.toContain('/private/')
    expect(css).not.toContain('</style>')
  })
})
