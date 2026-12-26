<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Trash2, ArrowRight } from 'lucide-vue-next'
import { useApp } from './store'
import { api, notify } from './api'
import { emptyRule, orderCollections } from './rules'
import type { Entity, Rule } from './types'
import Dialog from './Dialog.vue'
import RuleBuilder from './RuleBuilder.vue'
const app = useApp(),
  route = useRoute(),
  router = useRouter()
const { group, id, rules } = app.editor!,
  lib = app.lib!
const tag = group === 'tags',
  folder = group === 'collections',
  smart = !tag && !folder
const tagObj = lib.tags.find((t) => t.id === id),
  folderObj = lib.collections.find((c) => c.id === id)
const item = tag ? tagObj : folder ? folderObj : lib.smart.find((c) => c.id === id)
const palette = ['#e796aa', '#a695ed', '#edb277', '#79bfa7', '#77b0eb', '#aab4ce', '#6bc8d4']
const field = tag ? 'tag' : folder ? 'collection' : 'smart collection'
const name = ref(item?.name || ''),
  color = ref(
    (tag ? tagObj : folderObj)?.color ||
      palette[(tag ? lib.tags.length : lib.collections.length) % palette.length],
  )
const description = ref(tagObj?.description || ''),
  parent = ref<number | null>(folderObj?.parent_id ?? null),
  position = ref<number>(folderObj?.position ?? 0)
const rule: Rule = rules || lib.smart.find((c) => c.id === id)?.rules || emptyRule()
const draft = ref<Rule>(JSON.parse(JSON.stringify('all' in rule || 'any' in rule ? rule : { all: [rule] })))
const target = ref(0),
  working = ref(false),
  error = ref('')
const parents = computed(() =>
  orderCollections(lib.collections).filter(({ item }) => {
    let current: typeof item | undefined = item
    while (current) {
      if (current.id === id) return false
      current = lib.collections.find((c) => c.id === current?.parent_id)
    }
    return true
  }),
)
async function save(operation: 'save' | 'delete' | 'merge') {
  if (working.value) return
  const dest = lib.tags.find((t) => t.id === target.value)
  if (
    operation === 'merge' &&
    !window.confirm(
      'Merge “' +
        item?.name +
        '” into “' +
        dest?.name +
        '”? This replaces all assignments and removes the old tag.',
    )
  )
    return
  if (
    operation === 'delete' &&
    !window.confirm(
      'Delete “' +
        item?.name +
        '”? All fonts stay in your library. Any saved rules using this ' +
        field +
        ' may need updating.',
    )
  )
    return
  working.value = true
  error.value = ''
  try {
    const path = '/' + group + (id ? '/' + id : '')
    let created: Entity | undefined
    if (operation === 'merge') await api(path + '/merge', 'POST', { target_id: target.value })
    else if (operation === 'delete') await api(path, 'DELETE')
    else {
      const body = {
        name: name.value.trim(),
        ...(smart
          ? { rules: draft.value }
          : tag
            ? { color: color.value, description: description.value }
            : { color: color.value, parent_id: parent.value, position: position.value }),
      }
      created = await api<Entity>(path, id ? 'PATCH' : 'POST', body)
    }
    await app.refresh()
    if (created && app.assign && app.assign.field === group && !id) app.assign.auto = created.id
    if (
      operation !== 'save' &&
      route.query.scope === (tag ? 'tag' : folder ? 'collection' : 'smart') + '.' + id
    )
      await router.replace({ name: 'library' })
    app.editor = undefined
    notify(operation === 'merge' ? 'Tags merged.' : operation === 'delete' ? 'Removed.' : 'Saved.')
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Could not save your changes.'
  } finally {
    working.value = false
  }
}
</script>
<template>
  <Dialog
    :title="(id ? 'Edit ' : 'New ') + field"
    :width="smart ? '740px' : '490px'"
    @close="app.editor = undefined"
  >
    <form id="collection-edit" class="stack" @submit.prevent="save('save')">
      <label class="form-label"
        >Name<input v-model="name" class="field" placeholder="Name" maxlength="90" autofocus required
      /></label>
      <div v-if="!smart" class="row wrap">
        <button
          v-for="v in palette"
          :key="v"
          class="swatch"
          type="button"
          :class="{ selected: v === color }"
          :style="{ background: v }"
          :aria-label="'Set color ' + v"
          @click="color = v"
        />
        <input v-model="color" type="color" aria-label="Custom color" />
      </div>
      <label v-if="folder" class="form-label"
        >Parent collection<select v-model="parent" class="field">
          <option :value="null">Top level</option>
          <option v-for="row in parents" :key="row.item.id" :value="row.item.id">
            {{ '— '.repeat(row.depth) + row.item.name }}
          </option>
        </select></label
      >
      <label v-if="folder" class="form-label">
        Display order
        <input v-model.number="position" type="number" min="0" max="999999" step="1" class="field" aria-label="Display order" required />
        <small class="muted">Lower numbers come first. Ties are sorted by name.</small>
      </label>
      <label v-if="tag" class="form-label"
        >Description<textarea
          v-model="description"
          class="field"
          maxlength="1000"
          placeholder="Optional context about this tag"
        />
      </label>
      <details v-if="tag && id && lib.tags.length > 1">
        <summary class="muted">Merge into another tag</summary>
        <div class="row combine">
          <select v-model="target" class="field" aria-label="Target tag">
            <option :value="0" disabled>Choose tag…</option>
            <option v-for="t in lib.tags.filter((t) => t.id !== id)" :key="t.id" :value="t.id">
              {{ t.name }}
            </option></select
          ><button class="btn" type="button" :disabled="!target || working" @click="save('merge')">
            Merge <ArrowRight />
          </button>
        </div>
      </details>
      <template v-if="smart"
        ><p class="muted">Matching families are included automatically as your library changes.</p>
        <RuleBuilder v-model="draft" :library="lib"
      /></template>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
    </form>
    <template #footer>
      <button v-if="id" class="btn danger" :disabled="working" @click="save('delete')">
        <Trash2 />Delete
      </button>
      <div class="spacer" />
      <button class="btn" @click="app.editor = undefined">Cancel</button>
      <button type="submit" form="collection-edit" class="btn primary" :disabled="!name.trim() || working">
        {{ id ? 'Save' : 'Create' }}
      </button>
    </template>
  </Dialog>
</template>
<style scoped>
.swatch {
  width: 24px;
  height: 24px;
  border-radius: 100%;
}
.selected {
  outline: 2px solid var(--ink);
  outline-offset: 2px;
}
.combine {
  margin-top: 12px;
}
</style>
