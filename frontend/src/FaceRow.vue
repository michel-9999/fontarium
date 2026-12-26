<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight } from 'lucide-vue-next'
import { faceLabel, fontStyle, initialType, useFace } from './studio'
import type { DetailedFace } from './types'
const props = defineProps<{ face: DetailedFace; faces: DetailedFace[]; text: string }>()
defineEmits<{ select: [id: number] }>()
const { name, problem } = useFace(() => props.face)
const style = computed(() => fontStyle(name.value, props.face, initialType(props.face)))
</script>

<template>
  <button type="button" class="style-row" @click="$emit('select', face.id)">
    <span>{{ faceLabel(face, faces) }}<small>{{ face.weight }} · {{ face.format }}{{ face.axes.length ? ' · Variable' : '' }}</small></span>
    <span v-if="name" class="row-sample" :style="style">{{ text }}</span>
    <span v-else class="muted">{{ problem || 'Loading…' }}</span>
    <ArrowUpRight :size="18" />
  </button>
</template>

<style scoped>
.style-row{display:grid;align-items:center;gap:20px;grid-template-columns:minmax(90px,25%) 1fr 22px;width:100%;text-align:left;padding:26px 0;background:none;color:var(--ui);border:0;border-top:1px solid var(--line);font-size:14px;overflow-wrap:anywhere}
.style-row:hover{color:var(--hot)}
small{display:block;color:var(--muted);margin-top:7px;font-size:12px}
.row-sample{color:var(--type);font-size:clamp(34px,4vw,58px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.5}
</style>
