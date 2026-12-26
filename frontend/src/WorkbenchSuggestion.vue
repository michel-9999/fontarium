<script setup lang="ts">
import { computed } from 'vue'
import { CircleCheck } from 'lucide-vue-next'
import { fontStyle, initialType, useFace } from './studio'
import type { Summary } from './types'
const props = defineProps<{ family:Summary; current:boolean; text:string }>()
const face = computed(() => props.family.faces.find(f=>f.id===props.family.preview_id))
const {name,problem} = useFace(() => face.value)
const style = computed(() => face.value ? fontStyle(name.value,face.value,initialType(face.value)) : {})
</script>

<template>
  <button type="button" class="suggestion" :aria-pressed="current" :disabled="!face || !!problem">
    <strong>{{ family.name }}<CircleCheck v-if="current" :size="16" /></strong>
    <span v-if="name" :style="style" dir="auto">{{ text || family.name }}</span>
    <small v-else>{{ problem || 'Loading…' }}</small>
  </button>
</template>

<style scoped>
.suggestion{display:flex;flex-direction:column;text-align:left;border-radius:10px;background:var(--surf);border:1px solid var(--line);padding:14px;min-height:136px;overflow:hidden}
.suggestion[aria-pressed=true]{border-color:var(--hot);background:var(--active);box-shadow:inset 0 0 0 .4px var(--hot)}
.suggestion:hover{border-color:var(--muted)}
strong{display:flex;width:100%;justify-content:space-between;align-items:center;font-size:12.5px;font-weight:530;gap:7px;overflow-wrap:anywhere;color:var(--ui)}
.suggestion[aria-pressed=true] strong{color:var(--hot)}
span{display:block;width:100%;font-size:clamp(23px,2.1vw,36px);line-height:1.55;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--type);margin:auto;text-align:center;letter-spacing:-.3px}
@media(max-width:680px){.suggestion{padding:10px;min-height:96px}}
</style>
