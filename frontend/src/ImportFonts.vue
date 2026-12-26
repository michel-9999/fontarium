<script setup lang="ts">
import { computed, ref } from 'vue'
import { FileType, LoaderCircle, UploadCloud, X } from 'lucide-vue-next'
import { useApp } from './store'
import { formatSize } from './rules'
import Dialog from './Dialog.vue'
const app = useApp()
const files = ref<File[]>([]),
  busy = ref(false),
  drag = ref(false),
  error = ref('')
const picker = ref<HTMLInputElement>()
const rights = ref({ preview: false, convert: false, export: false, commercial: false })
const labels = {
  preview: 'Private browser previews',
  convert: 'Converting previews and extracting individual faces',
  export: 'Exporting the fonts in project ZIP files',
  commercial: 'Commercial use',
}
const total = computed(() => files.value.reduce((sum, f) => sum + f.size, 0))
const limit = computed(() => app.settings!.max_upload_mb)
const invalid = computed(() => files.value.length > 5000 || total.value > limit.value * 1024 ** 2)
function drop(event: DragEvent) {
  drag.value = false
  add(event.dataTransfer?.files)
}
function add(list?: FileList | null) {
  if (!list || busy.value) return
  files.value.push(...list)
  if (picker.value) picker.value.value = ''
  error.value = ''
}
async function upload() {
  if (!files.value.length || invalid.value || busy.value) return
  error.value = ''
  busy.value = true
  const body = new FormData()
  for (const f of files.value) body.append('files', f)
  for (const [key, val] of Object.entries(rights.value)) if (val) body.append(key, 'true')
  try {
    await app.startJob('/imports', body)
    app.importOpen = false
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Upload failed.'
  } finally {
    busy.value = false
  }
}
function close() {
  if (!busy.value) app.importOpen = false
}
</script>
<template>
  <Dialog title="Import fonts" width="560px" @close="close">
    <div class="stack">
      <input
        ref="picker"
        type="file"
        accept=".ttf,.otf,.woff,.woff2,.ttc,.otc,.zip,.txt,.md"
        multiple
        hidden
        @change="add(picker?.files)"
      />
      <button
        class="drop stack"
        :class="{ over: drag }"
        :disabled="busy"
        @dragover.prevent="drag = true"
        @dragleave.prevent="drag = false"
        @drop.prevent="drop"
        @click="picker?.click()"
      >
        <UploadCloud class="accent" :size="35" />
        <strong>Drop fonts or ZIP files here</strong>
        <small>TTF, OTF, WOFF, WOFF2, TTC, OTC · {{ limit }} MiB per batch</small>
        <span class="btn small">Choose files</span>
      </button>
      <div v-if="files.length" class="stack">
        <div class="row">
          <strong
            >{{ files.length }} {{ files.length === 1 ? 'file' : 'files' }} · {{ formatSize(total) }}</strong
          >
          <div class="spacer" />
          <button class="link" :disabled="busy" @click="files = []">Remove all</button>
        </div>
        <div class="chosen">
          <div v-for="(file, i) in files.slice(0, 100)" :key="i" class="row">
            <FileType :size="16" /><span class="truncate">{{ file.name }}</span>
            <div class="spacer" />
            <button
              class="icon-btn"
              :disabled="busy"
              :aria-label="'Remove ' + file.name"
              @click="files.splice(i, 1)"
            >
              <X />
            </button>
          </div>
          <small v-if="files.length > 100">And {{ files.length - 100 }} more files</small>
        </div>
      </div>
      <p class="muted">
        Include license files with the fonts they cover. Import separately when rights differ.
      </p>
      <h3>Usage permissions</h3>
      <p class="muted">
        Check only rights you have verified for every font in this batch. You can also review permissions
        later on the family’s License tab.
      </p>
      <label v-for="(label, k) in labels" :key="k" class="row"
        ><input v-model="rights[k]" :disabled="busy" type="checkbox" />{{ label }}</label
      >
      <p v-if="invalid" class="error">Choose up to 5,000 files totaling at most {{ limit }} MiB.</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </div>
    <template #footer
      ><button class="btn" :disabled="busy" @click="close">Cancel</button
      ><button class="btn primary" :disabled="!files.length || invalid || busy" @click="upload">
        <LoaderCircle v-if="busy" class="busy-icon" />{{ busy ? 'Uploading…' : 'Import fonts' }}
      </button></template
    >
  </Dialog>
</template>
<style scoped>
.drop {
  gap: 9px;
  justify-content: center;
  align-items: center;
  text-align: center;
  padding: 24px 12px;
  border: 1px dashed var(--dim);
  border-radius: 11px;
  background: var(--bar);
}
.drop:hover,
.over {
  background: var(--active);
  border-color: var(--hot);
}
.drop > * {
  pointer-events: none;
}
.drop strong {
  font-size: 17px;
  font-weight: 570;
}
.drop .btn {
  margin-top: 5px;
}
.chosen {
  max-height: 130px;
  overflow: auto;
}
.muted {
  font-size: 13px;
}
</style>
