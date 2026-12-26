<script setup lang="ts">
import { computed } from 'vue'
import { RotateCcw } from 'lucide-vue-next'
import type { DetailedFace } from './types'
import { initialType, type TypeSettings } from './studio'

const props = defineProps<{ face: DetailedFace }>()
const model = defineModel<TypeSettings>({ required: true })
const named = computed(() => props.face.instances.findIndex(instance =>
  props.face.axes.every(axis => model.value.axes[axis.tag] === (instance.coordinates[axis.tag] ?? axis.default)),
))
function choose(index: number) {
  const item = props.face.instances[index]
  model.value.axes = { ...initialType(props.face).axes, ...(item?.coordinates || {}) }
}
function feature(tag: string, value: string) {
  if (value === 'auto') delete model.value.features[tag]
  else model.value.features[tag] = Number(value)
}
const captions: Record<string, string> = {
  liga: 'Standard ligatures', dlig: 'Discretionary ligatures', calt: 'Contextual alternates',
  kern: 'Kerning', swsh: 'Swashes', smcp: 'Small caps', c2sc: 'Caps to small caps',
  frac: 'Fractions', onum: 'Oldstyle numerals', tnum: 'Tabular numbers', zero: 'Slashed zero',
  salt: 'Stylistic alternates', sups: 'Superscript', subs: 'Subscript', locl: 'Localized forms',
}
</script>

<template>
  <div class="type-tools">
    <div v-if="face.axes.length">
      <div class="tool-header">
        <h3>Variable axes</h3>
        <button class="icon-btn" type="button" title="Reset axes" aria-label="Reset axes" @click="choose(-1)"><RotateCcw :size="15" /></button>
      </div>
      <select v-if="face.instances.length" :value="named" aria-label="Named instance" @change="choose(Number(($event.target as HTMLSelectElement).value))">
        <option value="-1" disabled>Custom instance</option>
        <option v-for="(item, index) in face.instances" :key="index" :value="index">{{ item.name }}</option>
      </select>
      <label v-for="axis in face.axes" :key="axis.tag" class="axis">
        <span>{{ axis.name || axis.tag }} <small>{{ axis.tag }}</small> <output>{{ model.axes[axis.tag] }}</output></span>
        <input v-model.number="model.axes[axis.tag]" :min="axis.min" :max="axis.max" :step="axis.max-axis.min > 100 ? 1 : 0.01" type="range">
      </label>
    </div>
    <details v-if="face.features.length">
      <summary>OpenType features · {{ face.features.length }}</summary>
      <p class="muted">Availability depends on the text, script and browser.</p>
      <label v-for="tag in face.features" :key="tag" class="setting">
        <span><code>{{ tag }}</code> {{ captions[tag] || '' }}</span>
        <select :aria-label="'Feature ' + tag" :value="model.features[tag] ?? 'auto'" @change="feature(tag, ($event.target as HTMLSelectElement).value)">
          <option value="auto">Auto</option>
          <option value="1">On</option>
          <option value="0">Off</option>
        </select>
      </label>
    </details>
  </div>
</template>

<style scoped>
.type-tools{font-size:13px;min-width:0;color:var(--ui)}
.tool-header,.setting,.axis span{display:flex;align-items:center;justify-content:space-between;gap:8px}
.tool-header{margin-bottom:9px}
.tool-header h3{margin:0;font-size:15px;color:var(--ink);font-weight:600}
.axis{display:block;margin-top:14px}
.axis output{margin-left:auto;font-variant-numeric:tabular-nums}
.axis input{width:100%;margin:7px 0 0;accent-color:var(--red)}
.axis small{font-family:monospace;color:var(--muted)}
select{width:100%;min-width:0;background:var(--bar);color:var(--ink);border:1px solid var(--edge);border-radius:7px;padding:8px}
summary{font-size:14px;font-weight:550;cursor:pointer;color:var(--ink)}
details{margin-top:16px}
.setting{margin:6px 0;line-height:1.55}
.setting select{width:77px;flex-shrink:0}
code{font-weight:600;color:var(--hot)}
</style>
