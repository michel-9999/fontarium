<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Folder, Plus, LoaderCircle } from 'lucide-vue-next'
import { useApp } from './store'
import { api, notify } from './api'
import Dialog from './Dialog.vue'
import type { Family } from './types'
const a = useApp(),
  { field, id } = a.assign!,
  isTag = field === 'tags',
  selected = ref<number[]>([]),
  family = ref(''),
  loaded = ref(false)
const error = ref(''),
  busy = ref(false),
  q = ref('')
const items = computed(() =>
  a.lib![field].filter((v) => v.name.toLocaleLowerCase().includes(q.value.toLocaleLowerCase())),
)
onMounted(async () => {
  try {
    const item = await api<Family>('/fonts/' + id)
    family.value = item.name
    selected.value = item[field]
    loaded.value = true
  } catch (e) {
    error.value = String(e)
  }
})
watch(
  () => a.assign?.auto,
  (v) => {
    if (v) {
      selected.value.push(v)
      q.value = ''
    }
  },
)
async function save() {
  busy.value = true
  try {
    await api('/fonts/' + id + '/personal', 'PATCH', { [field]: selected.value })
    await a.refresh()
    a.assign = undefined
    notify('Family updated.')
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <Dialog :title="isTag ? 'Edit tags' : 'Edit collections'" @close="a.assign = undefined">
    <div class="stack">
      <p v-if="error" class="error">{{ error }}</p>
      <LoaderCircle v-if="!loaded && !error" class="busy-icon" />
      <template v-if="loaded">
        <span class="muted">{{ family }}</span>
        <input
          v-if="a.lib![field].length > 7"
          v-model="q"
          class="field"
          placeholder="Filter by name"
          aria-label="Filter by name"
        />
        <div class="choices">
          <label v-for="item in items" :key="item.id" class="row">
            <i v-if="isTag" :style="{ background: item.color }" /><Folder
              v-else
              :size="17"
              :color="item.color"
            />
            <span class="truncate">{{ item.name }}</span>
            <div class="spacer" />
            <input v-model="selected" type="checkbox" :value="item.id" />
          </label>
        </div>
        <button class="btn" @click="a.editor = { group: field }">
          <Plus />New {{ isTag ? 'tag' : 'collection' }}
        </button>
      </template>
    </div>
    <template #footer>
      <button class="btn" @click="a.assign = undefined">Cancel</button>
      <button class="btn primary" :disabled="!loaded || busy" @click="save">Save</button>
    </template>
  </Dialog>
</template>
<style scoped>
label {
  padding: 10px 8px;
  cursor: pointer;
  border-radius: 6px;
}
label:hover {
  background: var(--soft);
}
i {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex: none;
}
.choices {
  overflow: auto;
  max-height: 40vh;
}
</style>
