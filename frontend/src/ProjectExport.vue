<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Archive } from 'lucide-vue-next'
import Dialog from './Dialog.vue'
import { useApp } from './store'
import { api } from './api'
import type { Preset } from './types'
const a = useApp(),
  target = a.exportRequest!,
  presets = ref<Preset[]>([]),
  chosen = ref<number[]>([]),
  busy = ref(false),
  error = ref('')
onMounted(async () => {
  try {
    presets.value = await api<Preset[]>('/presets')
  } catch (e) {
    error.value = String(e)
  }
})
async function run() {
  busy.value = true
  try {
    await a.startJob('/exports', { ...target, preset_ids: chosen.value })
    a.exportRequest = undefined
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <Dialog title="Export fonts" @close="a.exportRequest = undefined">
    <div class="stack">
      <h3>
        {{
          target.ids
            ? target.ids.length + (target.ids.length === 1 ? ' family' : ' families')
            : 'All matching families across every page'
        }}
      </h3>
      <p class="muted">
        Create a ZIP of eligible original files, license notices and metadata. The job log lists any files
        excluded by your permission settings.
      </p>
      <template v-if="presets.length">
        <h3>Include workbench presets</h3>
        <small>Presets may include background images and sample text.</small>
        <label v-for="preset in presets" :key="preset.id" class="row"
          ><input v-model="chosen" type="checkbox" :value="preset.id" />{{ preset.name }}</label
        >
      </template>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
    <template #footer
      ><button class="btn" @click="a.exportRequest = undefined">Cancel</button
      ><button class="btn primary" :disabled="busy" @click="run"><Archive />Create ZIP</button></template
    >
  </Dialog>
</template>
