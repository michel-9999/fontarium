<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, watch } from 'vue'
import { LockKeyhole, LoaderCircle, TriangleAlert } from 'lucide-vue-next'
import type { Summary, Preferences } from './types'
import { pickFace } from './rules'
import { loadFont, releaseFont } from './api'
const props = defineProps<{ item: Summary; p: Preferences }>()
const preview = computed(() => pickFace(props.item, props.p.style))
const root = ref<HTMLElement>(),
  visible = ref(false),
  name = ref(''),
  error = ref(''),
  retry = ref(0)
let observer: IntersectionObserver
onMounted(() => {
  observer = new IntersectionObserver(
    ([entry]) => {
      visible.value = entry.isIntersecting
    },
    { rootMargin: '160px 0px' },
  )
  if (root.value) observer.observe(root.value)
})
onUnmounted(() => observer?.disconnect())
watch(
  [visible, () => preview.value.face?.preview, retry],
  ([yes, url], _, cleanup) => {
    name.value = ''
    error.value = ''
    const face = preview.value.face
    if (!yes || !url || !face) return
    let valid = true
    cleanup(() => {
      valid = false
      releaseFont(face)
    })
    loadFont(face)
      .then((css) => {
        if (valid) name.value = css
      })
      .catch((e) => {
        if (valid) error.value = e instanceof Error ? e.message : 'Could not render font'
      })
  },
  { immediate: true },
)
const style = computed(() => {
  const f = preview.value
  const size =
    props.p.layout === 'compact'
      ? Math.min(props.p.size, 28)
      : props.p.layout === 'list'
        ? Math.min(props.p.size, 48)
        : props.p.size
  return {
    fontFamily: name.value,
    fontSize: size + 'px',
    fontWeight: f.weight,
    fontStyle: f.italic ? 'italic' : 'normal',
    color: props.p.fg || 'var(--type)',
    fontVariationSettings: f.face?.axes.some((a) => a.tag === 'ital')
      ? '"ital" ' + (f.italic ? 1 : 0)
      : undefined,
  }
})
</script>
<template>
  <div
    ref="root"
    class="specimen"
    :style="{ backgroundColor: p.bg || undefined }"
    :title="p.text || item.name"
  >
    <small v-if="!preview.face?.preview" class="inline"
      ><LockKeyhole :size="14" />Review preview rights</small
    >
    <small v-else-if="error" class="inline issue" :title="error" @click.stop="retry++"
      ><TriangleAlert :size="14" />Preview failed · Retry</small
    >
    <template v-else-if="name">
      <span class="specimen-text" :style="style">{{ p.text || item.name }}</span>
      <small v-if="preview.fallback" class="fallback">{{ preview.face?.style }} shown</small>
    </template>
    <LoaderCircle v-else-if="visible" class="busy-icon muted" :size="18" aria-label="Loading preview" />
  </div>
</template>
<style scoped>
.specimen {
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  position: relative;
  overflow: hidden;
  padding: 0 12px;
  height: 100%;
}
.specimen-text {
  white-space: pre;
  display: block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.55;
  font-synthesis: none;
  letter-spacing: normal;
}
.fallback {
  display: block;
  font:
    11px Inter,
    sans-serif;
  position: absolute;
  bottom: 1px;
  left: 8px;
  color: var(--muted);
  max-width: 95%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.issue {
  color: var(--hot);
}
.list .specimen,
.compact .specimen {
  align-items: flex-start;
}
</style>
