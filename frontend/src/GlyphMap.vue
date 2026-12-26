<script setup lang="ts">
import { computed, ref, watch, type CSSProperties } from 'vue'
import { ChevronLeft, ChevronRight, Copy } from 'lucide-vue-next'
import { api, notify, report } from './api'
import { codepoint, faceLabel, toClipboard } from './studio'
import type { DetailedFace } from './types'

interface Glyph { name: string; codepoint: number }
interface Block { name: string; start: number; end: number }
interface GlyphPage { items: Glyph[]; total: number; blocks?: Block[] }

const props = defineProps<{ face: DetailedFace; faces: DetailedFace[]; specimen: CSSProperties }>()
defineEmits<{ select: [id:number] }>()
const block = ref('')
const blocks = ref<Block[]>([])
const offset = ref(0)
const limit = 70
const results = ref<GlyphPage>({ items: [], total: 0 })
const selected = ref<Glyph>()
const loading = ref(false)
const warning = ref('')
const currentBlock = computed(() => blocks.value.find(b => b.name === block.value))
watch(() => props.face.id, () => { block.value = ''; offset.value = 0; blocks.value = [] })
watch(block, () => { offset.value = 0 })
watch([block, offset, () => props.face.id], async (_, __, cleanup) => {
  const request = new AbortController()
  cleanup(() => request.abort())
  loading.value = true
  warning.value = ''
  const range = currentBlock.value
  const filter = range ? '&start=' + range.start + '&end=' + range.end : ''
  try {
    const data = await api<GlyphPage>('/faces/' + props.face.id + '/glyphs?offset=' + offset.value +
      '&limit=' + limit + filter, 'GET', undefined, request.signal)
    if (request.signal.aborted) return
    results.value = data
    if (!range && data.blocks) blocks.value = data.blocks
    selected.value = data.items.find(g => g.codepoint === 103) || data.items.find(g => /\p{Letter}/u.test(String.fromCodePoint(g.codepoint))) || data.items[0]
  } catch (e) {
    if (!request.signal.aborted) warning.value = e instanceof Error ? e.message : 'Unable to load this page.'
  } finally { if (!request.signal.aborted) loading.value = false }
}, { immediate: true })

async function copy(glyph: Glyph) {
  try { await toClipboard(String.fromCodePoint(glyph.codepoint)); notify('Character copied') }
  catch (error) { report(error) }
}
</script>

<template>
  <div class="glyph-page">
    <article class="panel map-grid">
      <header>
        <h2>Character map</h2>
        <select v-model="block" aria-label="Filter Unicode block">
          <option value="">All Unicode blocks</option>
          <option v-for="group in blocks" :key="group.start" :value="group.name">{{ group.name }}</option>
        </select>
      </header>
      <p v-if="loading" role="status">Loading glyphs…</p>
      <p v-else-if="warning" role="alert">{{ warning }}</p>
      <p v-else-if="!results.total">No encoded characters found in this range.</p>
      <div v-else class="cells">
        <button v-for="g in results.items" :key="g.codepoint" type="button" class="glyph"
          :aria-label="codepoint(g.codepoint) + ' ' + g.name" :title="codepoint(g.codepoint) + ' ' + g.name"
          :aria-pressed="g.codepoint === selected?.codepoint" @click="selected = g">
          <span :style="specimen">{{ String.fromCodePoint(g.codepoint) }}</span>
          <small v-if="g.codepoint === 32">SPACE</small>
          <small v-else-if="g.codepoint === 160">NBSP</small>
          <small v-else-if="g.codepoint === 173">SHY</small>
        </button>
      </div>
      <footer>
        <span>{{ results.total ? offset + 1 : 0 }}–{{ Math.min(offset + limit, results.total) }} of {{ results.total.toLocaleString() }}</span>
        <div class="row">
          <button type="button" class="icon-btn" :disabled="loading || !offset" aria-label="Previous characters" @click="offset -= limit"><ChevronLeft :size="18" /></button>
          <button type="button" class="icon-btn" :disabled="loading || offset+limit >= results.total" aria-label="Next characters" @click="offset += limit"><ChevronRight :size="18" /></button>
        </div>
      </footer>
    </article>

    <aside v-if="selected && !warning && !loading" class="panel map-detail">
      <div class="glyph-art" :style="specimen">{{ String.fromCodePoint(selected.codepoint) }}</div>
      <h2>{{ selected.name || 'Unnamed character' }}</h2>
      <code>{{ codepoint(selected.codepoint) }}</code>
      <select :value="face.id" aria-label="Glyph style" @change="$emit('select', Number(($event.target as HTMLSelectElement).value))">
        <option v-for="f in faces" :key="f.id" :value="f.id">{{ faceLabel(f, faces) }}</option>
      </select>
      <button type="button" class="btn primary" @click="copy(selected)"><Copy :size="16" />Copy character</button>
    </aside>
  </div>
  <p class="muted footnote">Coverage comes from the Unicode map. Combining marks, joining scripts and color glyphs may render differently in context or in another browser.</p>
</template>

<style scoped>
.glyph-page{display:grid;grid-template-columns:1.88fr minmax(245px,1fr);gap:20px;align-items:start}
.map-grid,.map-detail{padding:22px;min-width:0}
header,footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h2{font-size:17px;font-weight:600;letter-spacing:-.3px;margin:0}
select{max-width:100%;border:1px solid var(--edge);background:var(--bar);color:var(--ink);padding:9px 10px;border-radius:7px}
header select{width:min(235px,100%)}
.cells{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:6px;margin:20px 0}
.glyph{position:relative;display:grid;place-items:center;min-width:0;aspect-ratio:1/1;overflow:hidden;padding:0;border-radius:7px;border:1px solid var(--edge);background:var(--soft);color:var(--type);font-size:clamp(23px,2.1vw,36px);line-height:1}
.glyph small{font:9px Inter,sans-serif;position:absolute;bottom:40%}
.glyph:hover{border-color:var(--muted)}
.glyph[aria-pressed=true]{color:var(--hot);background:var(--active);border-color:var(--hot)}
footer,.footnote{font-size:13px;color:var(--muted)}
.map-detail{display:flex;flex-direction:column;gap:20px;padding:17px 17px 26px;position:sticky;top:15px}
.glyph-art{border-radius:8px;display:grid;place-items:center;overflow:hidden;aspect-ratio:1/1;color:#301621;background:#f2adbd;font-size:clamp(100px,16vw,280px);line-height:1}
.map-detail h2{margin-top:14px;text-transform:lowercase;overflow-wrap:anywhere;font-size:21px}
.map-detail h2::first-letter{text-transform:uppercase}
.map-detail code{font-size:16px;color:var(--hot);padding-bottom:20px;border-bottom:1px solid var(--line)}
.map-detail h2,.map-detail code,.map-detail select,.map-detail button{margin-inline:8px}
.footnote{line-height:1.5}
@media(max-width:1180px){.cells{grid-template-columns:repeat(7,minmax(0,1fr))}}
@media(max-width:800px){.glyph-page{grid-template-columns:1fr}.map-detail{display:grid;grid-template-columns:33% 1fr;gap:10px;padding:14px;position:static}.map-detail h2,.map-detail code,.map-detail select,.map-detail button{margin:0;min-width:0}.map-detail h2{font-size:15px}.map-detail code{padding:0;border:0}.glyph-art{grid-row:span 4;align-self:center;font-size:18vw}.map-grid{padding:12px}}
</style>
