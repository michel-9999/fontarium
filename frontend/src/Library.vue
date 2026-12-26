<script setup lang="ts">
import { computed, ref, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Archive,
  ArchiveRestore,
  ArrowDownWideNarrow,
  ChevronLeft,
  ChevronRight,
  LayoutGrid,
  List,
  Rows4,
  Heart,
  Globe,
  HardDrive,
  Star,
  Ellipsis,
  RotateCcw,
  SlidersHorizontal,
  CheckSquare,
  ChevronDown,
  SearchX,
  LoaderCircle,
  Bookmark,
  RefreshCw,
  Upload,
  FolderPlus,
  Tags,
  PanelsTopLeft,
  Download,
  X,
  LibraryBig,
  AlertCircle,
} from 'lucide-vue-next'
import { api, report, notify } from './api'
import { useApp, prefDefaults } from './store'
import type { Rule, Summary, SearchResult, Layout, Sort } from './types'
import { combine, emptyRule, makeFilter, parseRule, readableColor, scopeState, type Shelf } from './rules'
import Specimen from './Specimen.vue'
import RuleBuilder from './RuleBuilder.vue'
import Dialog from './Dialog.vue'
const emit = defineEmits<{ openFamily: [number]; workbench: [number] }>()
const a = useApp(),
  route = useRoute(),
  router = useRouter()
const lib = computed(() => a.lib!),
  p = computed(() => a.prefs)
const query = computed(
  () => Object.fromEntries(Object.entries(route.query).filter(([, v]) => typeof v === 'string')) as Shelf,
)
const shelf = computed(() => scopeState(lib.value, query.value.scope))
const filters = computed(() => makeFilter(lib.value, query.value))
const search = computed(() => ({ q: query.value.q || '', rules: filters.value }))
const page = computed(() => Math.max(1, Math.floor(Number(route.query.page) || 1)))
const per = 36
const sortOpts: Record<Sort, string> = {
  recent: 'Recently added',
  name: 'Name A–Z',
  name_desc: 'Name Z–A',
  rating: 'Highest rated',
  styles: 'Most styles',
  updated: 'Last updated',
  popularity: 'Popularity',
  trending: 'Trending',
}
const layouts: Record<Layout, typeof List> = { grid: LayoutGrid, list: List, compact: Rows4 }
const colors = ref(false),
  advanced = ref(false),
  selection = ref(false),
  chosen = ref<number[]>([]),
  allMatching = ref(false),
  menu = ref<Summary>()
const action = ref('add_tag'),
  target = ref(0),
  working = ref(false)
const draft = ref<Rule>(emptyRule()),
  items = ref<Summary[]>([]),
  total = ref(0),
  pending = ref(false),
  failed = ref('')
const count = computed(() => (allMatching.value ? total.value : chosen.value.length))
const ids = computed(() => (allMatching.value ? { search: search.value } : { ids: chosen.value }))
const actionTarget = computed(() => (action.value.endsWith('_tag') ? lib.value.tags : lib.value.collections))
const filtering = computed(() =>
  Object.entries(query.value).some(([k, v]) => v && k !== 'scope' && k !== 'page'),
)
const queryKey = computed(() => JSON.stringify(search.value))
const first = computed(() => (page.value - 1) * per)
const isNew = computed(() => !lib.value.counts.all && !lib.value.counts.archived && !query.value.scope && !failed.value && !pending.value)
let previousRequest: AbortController | undefined
async function load() {
  previousRequest?.abort()
  const ctrl = (previousRequest = new AbortController())
  if (route.name !== 'library' || shelf.value.invalid) return
  pending.value = true
  failed.value = ''
  try {
    const result = await api<SearchResult>(
      '/fonts/search',
      'POST',
      { ...search.value, sort: p.value.sort, offset: first.value, limit: per },
      ctrl.signal,
    )
    if (ctrl.signal.aborted) return
    if (page.value > 1 && first.value >= result.total) {
      setFilter({ page: undefined })
      return
    }
    items.value = result.items
    total.value = result.total
  } catch (e) {
    if (!ctrl.signal.aborted) {
      failed.value = e instanceof Error ? e.message : 'Could not load fonts'
      items.value = []
    }
  } finally {
    if (!ctrl.signal.aborted) pending.value = false
  }
}
function setFilter(values: Record<string, string | undefined>) {
  router.replace({ name: 'library', query: { ...route.query, page: undefined, ...values } })
}
function clear() {
  router.replace({ name: 'library', query: { scope: route.query.scope } })
}
function toggleMatching() {
  allMatching.value = !allMatching.value
  chosen.value = []
}
function clearColors() {
  p.value.fg = ''
  p.value.bg = ''
}
function toggleSelect() {
  selection.value = !selection.value
  chosen.value = []
  allMatching.value = false
}
watch([queryKey, page, () => p.value.sort, lib], load, { immediate: true })
watch(queryKey, () => {
  chosen.value = []
  allMatching.value = false
  items.value = []
})
watch(
  () => p.value.sort,
  () => setFilter({ page: undefined }),
)
onMounted(() => {
  if (!lib.value.rankings && ['popularity', 'trending'].includes(p.value.sort)) p.value.sort = 'recent'
})
onUnmounted(() => previousRequest?.abort())
function previewReset() {
  const { text, size, style, fg, bg } = prefDefaults
  Object.assign(p.value, { text, size, style, fg, bg })
}
function editFilters() {
  const rules = parseRule(query.value.rules)
  draft.value = 'all' in rules || 'any' in rules ? rules : { all: [rules] }
  advanced.value = true
}
function applyRules() {
  setFilter({
    rules: 'all' in draft.value && !draft.value.all.length ? undefined : JSON.stringify(draft.value),
  })
  advanced.value = false
}
function saveRules() {
  const base = makeFilter(lib.value, { ...query.value, rules: undefined })
  const whole = combine([
    base,
    draft.value,
    ...(query.value.q ? [{ field: 'query', value: query.value.q }] : []),
  ])
  a.editor = { group: 'smart-collections', rules: whole }
  advanced.value = false
}
function open(item: Summary) {
  if (!selection.value) {
    emit('openFamily', item.id)
    return
  }
  if (allMatching.value) return
  if (chosen.value.includes(item.id)) chosen.value = chosen.value.filter((v) => v !== item.id)
  else chosen.value.push(item.id)
}
async function favorite(item: Summary) {
  await api('/fonts/' + item.id + '/personal', 'PATCH', { favorite: !item.favorite })
  item.favorite = !item.favorite
  await a.refresh()
}
async function bulk() {
  if (working.value) return
  const name = action.value.replaceAll('_', ' ')
  if (
    !window.confirm(
      'Apply “' +
        name +
        '” to ' +
        count.value +
        ' families' +
        (allMatching.value ? ' across all matching pages' : '') +
        '?',
    )
  )
    return
  working.value = true
  try {
    const result = await api<{ count: number }>('/bulk', 'POST', {
      ...ids.value,
      action: action.value,
      target_id: target.value || undefined,
    })
    toggleSelect()
    notify(result.count + ' families updated.')
    await a.refresh()
  } catch (e) {
    report(e)
  } finally {
    working.value = false
  }
}
async function menuAction(act: string) {
  const item = menu.value
  if (!item) return
  menu.value = undefined
  if (act === 'tags') a.editTags(item.id)
  if (act === 'collections') a.editCollections(item.id)
  if (act === 'workbench') emit('workbench', item.id)
  if (act === 'export') a.download(item.id)
  if (act === 'detail') emit('openFamily', item.id)
  if (act === 'archive') {
    await api('/fonts/' + item.id + '/personal', 'PATCH', { archived: !item.archived })
    await a.refresh()
    notify(item.name + (item.archived ? ' restored to the library.' : ' moved to Archived.'))
  }
}
const tags = computed(() => new Map(lib.value.tags.map((t) => [t.id, t])))
function tagStyle(id: number) {
  return { '--tag': readableColor(tags.value.get(id)?.color || '') }
}
function documentColor(key: string) {
  return getComputedStyle(document.body).getPropertyValue(key).trim()
}
const layout = computed(() => p.value.layout)
const activeSet = computed(() => new Set(chosen.value))
const pageSelected = computed(() => items.value.every((f) => activeSet.value.has(f.id)))
function selectPage() {
  if (pageSelected.value) chosen.value = chosen.value.filter((id) => !items.value.some((f) => f.id === id))
  else chosen.value = [...new Set([...chosen.value, ...items.value.map((f) => f.id)])]
}
</script>
<template>
  <div class="catalog">
    <div class="title-row row wrap">
      <h1 class="truncate">{{ shelf.name }}</h1>
      <span class="muted">{{ total.toLocaleString() }} {{ total === 1 ? 'family' : 'families' }}</span>
      <div class="spacer" />
      <label class="sort row"
        ><ArrowDownWideNarrow :size="17" /><select v-model="p.sort" aria-label="Sort fonts">
          <option
            v-for="(label, id) in sortOpts"
            v-show="lib.rankings || !['trending', 'popularity'].includes(id)"
            :key="id"
            :value="id"
            :disabled="!lib.rankings && ['trending', 'popularity'].includes(id)"
          >
            {{ label }}
          </option>
        </select></label
      >
      <div class="switch row">
        <button
          v-for="(ic, id) in layouts"
          :key="id"
          :aria-label="id + ' view'"
          :aria-pressed="layout === id"
          :title="id + ' view'"
          @click="p.layout = id"
        >
          <component :is="ic" :size="17" />
        </button>
      </div>
    </div>
    <div v-if="!isNew" class="controls">
      <div class="preview panel row">
        <label class="row"
          ><span>Aa</span
          ><datalist id="specimen-text">
            <option value="Midnight" />
            <option value="Alpine" />
            <option value="The quick brown fox jumps over the lazy dog." />
            <option value="0123456789" /></datalist
          ><input
            v-model="p.text"
            list="specimen-text"
            type="text"
            aria-label="Preview text"
            placeholder="Type something to preview…"
            maxlength="200"
        /></label>
        <div class="size row">
          <small>A</small
          ><input v-model.number="p.size" type="range" min="14" max="104" aria-label="Size" /><span>A</span
          ><output>{{ p.size }} px</output>
        </div>
        <select v-model="p.style" aria-label="Preview style">
          <option value="">Default style</option>
          <option value="400">Regular</option>
          <option value="700">Bold</option>
          <option value="400-i">Italic</option>
          <option value="700-i">Bold italic</option>
          <option v-for="n in [100, 200, 300, 500, 600, 800, 900]" :key="n" :value="String(n)">
            Weight {{ n }}
          </option>
        </select>
        <button class="color-trigger row" aria-label="Preview colors" @click="colors = true">
          <i :style="{ background: p.fg || 'var(--type)' }" /><ChevronDown :size="14" />
        </button>
        <button class="icon-btn reset" aria-label="Reset preview" title="Reset preview" @click="previewReset">
          <RotateCcw />
        </button>
      </div>
      <div class="row wrap filters">
        <select
          :value="query.category || ''"
          class="filter"
          :class="{ on: query.category }"
          aria-label="Category"
          @change="setFilter({ category: ($event.target as HTMLSelectElement).value || undefined })"
        >
          <option value="">All categories</option>
          <option v-for="name in lib.categories" :key="name">{{ name }}</option>
        </select>
        <select
          :value="query.tag || ''"
          class="filter"
          :class="{ on: query.tag }"
          aria-label="Tags"
          @change="setFilter({ tag: ($event.target as HTMLSelectElement).value || undefined })"
        >
          <option value="">Tags</option>
          <option v-for="t in lib.tags" :key="t.id" :value="t.id">{{ t.name }}</option>
        </select>
        <button class="btn small filter" :class="{ on: query.rules }" @click="editFilters">
          <SlidersHorizontal />More filters
        </button>
        <button v-if="filtering" class="link" @click="clear">Clear filters</button>
        <div class="spacer" />
        <button class="btn small filter" :class="{ on: selection }" @click="toggleSelect">
          <CheckSquare />{{ selection ? 'Cancel' : 'Select' }}
        </button>
        <label class="row variable"
          >Variable only<input
            type="checkbox"
            role="switch"
            :checked="!!query.variable"
            @change="setFilter({ variable: query.variable ? undefined : '1' })"
        /></label>
      </div>
      <div v-if="selection" class="bulk row wrap notice">
        <strong>{{ count }} selected</strong>
        <button
          class="link"
          @click="toggleMatching"
        >
          {{ allMatching ? 'Clear selection' : 'Select all ' + total + ' results' }}
        </button>
        <button v-if="!allMatching && items.length < total" class="link" @click="selectPage">
          {{ pageSelected ? 'Deselect page' : 'Select page' }}
        </button>
        <div class="spacer" />
        <select v-model="action" class="filter" aria-label="Bulk action" @change="target = 0">
          <option
            v-for="v in [
              'add_tag',
              'remove_tag',
              'add_collection',
              'remove_collection',
              'favorite',
              'unfavorite',
            ]"
            :key="v"
            :value="v"
          >
            {{ v.replaceAll('_', ' ') }}
          </option>
        </select>
        <select v-if="action.includes('_')" v-model="target" class="filter" aria-label="Apply to">
          <option :value="0">Choose…</option>
          <option v-for="t in actionTarget" :key="t.id" :value="t.id">{{ t.name }}</option>
        </select>
        <button
          class="btn primary small"
          :disabled="!count || working || (action.includes('_') && !target)"
          @click="bulk"
        >
          Apply
        </button>
        <button class="btn small" :disabled="!count" @click="a.exportRequest = ids">
          <Download />Export
        </button>
      </div>
    </div>
    <section v-if="failed || shelf.invalid" class="empty stack">
      <AlertCircle />
      <h2>{{ failed || 'This collection or tag no longer exists.' }}</h2>
      <button class="btn" @click="router.push('/')">All fonts</button
      ><button v-if="failed" class="btn" @click="load">Try again</button>
    </section>
    <section v-else-if="isNew" class="empty stack">
      <span class="empty-type">Aa</span>
      <h2>{{ a.running ? 'Preparing your fonts' : 'Build your font library' }}</h2>
      <p>
        {{
          a.running
            ? a.running.phase
            : 'Bring in your own fonts, mirror Google Fonts locally, or do both. Your library stays on this server.'
        }}
      </p>
      <div class="row wrap">
        <button v-if="a.running || a.reviews.length" class="btn primary" @click="a.showJobs()">
          <LoaderCircle v-if="a.running" class="busy-icon" />View jobs
        </button>
        <button v-else class="btn primary" @click="a.modal = 'Sync'"><RefreshCw />Sync Google Fonts</button>
        <button class="btn" @click="a.importOpen = true"><Upload />Import fonts</button>
      </div>
    </section>
    <section v-else-if="!items.length" class="empty stack">
      <LoaderCircle v-if="pending" class="busy-icon" />
      <template v-else>
        <SearchX />
        <h2>No matching fonts</h2>
        <p>
          {{
            query.scope?.startsWith('collection.')
              ? 'Use the menu on any font to add it to this collection.'
              : query.scope === 'archived' && !filtering
                ? 'Archived families appear here. Use the menu on any family to archive or restore it.'
                : 'Try different terms or adjust your filters.'
          }}
        </p>
        <button class="btn" @click="filtering ? clear() : router.push('/')">
          {{ filtering ? 'Reset search' : 'All fonts' }}
        </button>
      </template>
    </section>
    <div v-else class="families" :class="layout" :aria-busy="pending">
      <article
        v-for="f in items"
        :key="f.id"
        class="font panel"
        :class="{ chosen: selection && (activeSet.has(f.id) || allMatching) }"
        :style="{ '--preview-height': Math.max(186, p.size * 1.5 + 84) + 'px' }"
        @click="open(f)"
      >
        <div class="font-label row">
          <button class="family-name truncate" :title="f.name" @click.stop="open(f)">{{ f.name }}</button>
          <small v-if="f.variable" class="vf" title="Variable font">VF</small>
          <AlertCircle v-if="f.missing" :size="15" class="muted" aria-label="No longer available upstream" />
        </div>
        <div class="font-actions row" @click.stop>
          <input
            v-if="selection"
            type="checkbox"
            :aria-label="'Select ' + f.name"
            :checked="activeSet.has(f.id) || allMatching"
            :disabled="allMatching"
            @change="open(f)"
          />
          <template v-else
            ><button
              class="icon-btn"
              :class="{ liked: f.favorite }"
              :aria-label="'Favorite ' + f.name"
              :aria-pressed="f.favorite"
              @click="favorite(f)"
            >
              <Heart :fill="f.favorite ? 'currentColor' : 'none'" />
            </button>
            <button class="icon-btn" :aria-label="'Options for ' + f.name" @click="menu = f">
              <Ellipsis /></button
          ></template>
        </div>
        <Specimen :item="f" :p="p" />
        <span class="category truncate"
          >{{ f.category || 'Unknown' }}&nbsp; · &nbsp;{{ f.styles }}
          {{ f.styles === 1 ? 'style' : 'styles' }}</span
        >
        <span class="tag-space"
          ><span
            v-if="f.tags.length && tags.get(f.tags[0])"
            class="tag truncate"
            :style="tagStyle(f.tags[0])"
            :title="f.tags.map((id) => tags.get(id)?.name).join(', ')"
            >{{ tags.get(f.tags[0])?.name }}</span
          ><small v-if="f.tags.length > 1">+{{ f.tags.length - 1 }}</small></span
        >
        <span class="src inline" :title="f.source === 'local' ? 'My fonts' : 'Google Fonts'"
          ><Globe v-if="f.source === 'google'" :size="14" /><HardDrive v-else :size="14" /><span>{{
            f.source === 'local' ? 'My fonts' : 'Google Fonts'
          }}</span></span
        >
        <span class="rating inline" :aria-label="(f.rating || 0) + ' stars'"
          ><Star v-for="n in 5" :key="n" :size="14" :class="{ star: n <= (f.rating || 0) }"
        /></span>
      </article>
    </div>
    <footer v-if="total > 0 && items.length" class="row pager">
      <span
        >{{ first + 1 }}–{{ first + items.length }} of {{ total.toLocaleString() }}
        {{ total === 1 ? 'family' : 'families' }}</span
      >
      <div class="spacer" />
      <button
        class="icon-btn"
        aria-label="Previous page"
        :disabled="page === 1"
        @click="setFilter({ page: String(page - 1) })"
      >
        <ChevronLeft />
      </button>
      <span>{{ page }} / {{ Math.ceil(total / per) }}</span>
      <button
        class="icon-btn"
        aria-label="Next page"
        :disabled="first + items.length >= total"
        @click="setFilter({ page: String(page + 1) })"
      >
        <ChevronRight />
      </button>
    </footer>
  </div>
  <Dialog v-if="menu" :title="menu.name" width="360px" @close="menu = undefined">
    <div class="stack actions">
      <button class="btn ghost" @click="menuAction('detail')"><LibraryBig />View family</button>
      <button class="btn ghost" @click="menuAction('tags')"><Tags />Edit tags</button>
      <button class="btn ghost" @click="menuAction('collections')"><FolderPlus />Edit collections</button>
      <button class="btn ghost" @click="menuAction('workbench')"><PanelsTopLeft />Try in workbench</button>
      <button class="btn ghost" @click="menuAction('export')"><Download />Export family</button>
      <button class="btn ghost" @click="menuAction('archive')">
        <ArchiveRestore v-if="menu.archived" /><Archive v-else />
        {{ menu.archived ? 'Restore family' : 'Archive family' }}
      </button>
    </div>
  </Dialog>
  <Dialog v-if="advanced" title="More filters" width="720px" @close="advanced = false">
    <form id="filters" @submit.prevent="applyRules">
      <RuleBuilder v-model="draft" :library="lib" />
    </form>
    <template #footer>
      <button class="btn" @click="saveRules"><Bookmark />Save smart collection</button>
      <div class="spacer" />
      <button class="btn" @click="draft = emptyRule()"><X />Reset</button
      ><button class="btn primary" type="submit" form="filters">Apply filters</button>
    </template>
  </Dialog>
  <Dialog v-if="colors" title="Preview colors" width="370px" @close="colors = false">
    <div class="stack">
      <label class="row"
        >Text
        <div class="spacer" />
        <input
          type="color"
          :value="p.fg || documentColor('--type')"
          @input="p.fg = ($event.target as HTMLInputElement).value"
      /></label>
      <label class="row"
        >Background
        <div class="spacer" />
        <input
          type="color"
          :value="p.bg || documentColor('--surf')"
          @input="p.bg = ($event.target as HTMLInputElement).value"
      /></label>
      <div class="color-demo" :style="{ background: p.bg || 'var(--surf)', color: p.fg || 'var(--type)' }">
        Aa
      </div>
    </div>
    <template #footer
      ><button
        class="btn"
        @click="clearColors"
      >
        Reset</button
      ><button class="btn primary" @click="colors = false">Done</button></template
    >
  </Dialog>
</template>
<style scoped>
.catalog {
  container-type: inline-size;
}
.title-row {
  gap: 15px;
  margin-bottom: 21px;
}
.title-row h1 {
  max-width: 65%;
}
.sort {
  gap: 6px;
  color: var(--muted);
}
.sort select,
.preview select {
  border: 0;
  background: var(--bg);
  color: var(--ui);
  font-size: 13px;
  font-weight: 470;
  padding: 7px 2px;
}
.switch {
  background: var(--bar);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 2px;
  gap: 0;
}
.switch button {
  display: grid;
  place-items: center;
  width: 34px;
  height: 30px;
  border-radius: 6px;
  color: var(--muted);
}
.switch button[aria-pressed='true'] {
  background: var(--select);
  color: var(--ink);
}
.controls {
  position: sticky;
  top: -30px;
  padding: 10px 0 18px;
  margin-top: -10px;
  background: var(--bg);
  z-index: 5;
}
.preview {
  min-height: 58px;
  gap: 0;
  padding: 10px 13px;
  border-color: var(--edge);
  border-radius: 10px;
}
.preview label {
  flex: 1;
  gap: 16px;
  min-width: 100px;
}
.preview label > span {
  font-size: 19px;
  letter-spacing: -0.6px;
  font-weight: 500;
  line-height: 24px;
  padding: 0 15px 0 6px;
  border-right: 1px solid var(--edge);
}
.preview input[type='text'] {
  width: 100%;
  height: 34px;
  background: transparent;
  border: 0;
  padding: 0;
  outline: none;
  font-size: 15px;
  font-weight: 440;
}
.preview:focus-within {
  border-color: var(--dim);
}
.size,
.color-trigger {
  border-left: 1px solid var(--edge);
  border-right: 1px solid var(--edge);
  padding: 0 22px;
  gap: 14px;
  color: var(--ui);
  height: 26px;
}
.size input {
  width: clamp(70px, 13cqw, 144px);
  height: 5px;
}
.size span {
  font-size: 18px;
}
.size output {
  font-weight: 500;
  font-size: 14px;
  min-width: 48px;
  white-space: nowrap;
}
.preview select {
  background: var(--surf);
  margin: 0 20px;
  font-size: 13.5px;
}
.color-trigger i {
  display: block;
  width: 21px;
  height: 21px;
  border-radius: 100%;
  border: 1px solid var(--muted);
}
.color-trigger svg {
  color: var(--muted);
}
.reset {
  margin: 0 6px 0 18px;
  color: var(--ui);
}
.filters {
  margin-top: 17px;
}
.filter {
  font:
    480 13px Inter,
    sans-serif;
  max-width: 180px;
  padding: 7px 11px;
  background: var(--bg);
  border: 1px solid var(--edge);
  border-radius: 7px;
  height: 34px;
  color: var(--ui);
}
.filter.on {
  border-color: var(--hot);
  color: var(--hot);
  background: var(--active);
}
.filter option {
  background: var(--surf);
  color: var(--ink);
}
.filter svg {
  width: 15px;
  height: 15px;
}
.variable {
  font-size: 13px;
  color: var(--ui);
  margin-left: 5px;
  cursor: pointer;
}
.variable input {
  background: var(--select);
  border-radius: 12px;
  width: 32px;
  height: 18px;
  appearance: none;
  padding: 3px;
}
.variable input:before {
  display: block;
  border-radius: 100%;
  width: 12px;
  height: 12px;
  background: var(--muted);
  content: '';
}
.variable input:checked {
  background: var(--red);
}
.variable input:checked:before {
  background: white;
  transform: translateX(14px);
}
.bulk {
  margin-top: 12px;
}
.families {
  display: grid;
  gap: 16px;
}
.grid {
  grid-template-columns: repeat(auto-fill, minmax(min(320px, 100%), 1fr));
}
.font {
  display: grid;
  cursor: pointer;
  align-items: center;
  min-width: 0;
  transition: border-color 0.15s;
  content-visibility: auto;
}
.font:hover {
  border-color: var(--dim);
}
.font.chosen {
  border-color: var(--hot);
  background: var(--active);
}
.grid .font {
  height: var(--preview-height);
  padding: 0 18px;
  grid-template-columns: minmax(0, 1fr) max-content max-content;
  grid-template-rows: 49px minmax(0, 1fr) 46px;
  grid-template-areas: 'name name actions' 'preview preview preview' 'cat tags tags';
}
.font-label {
  grid-area: name;
  gap: 9px;
}
.family-name {
  text-align: left;
  font-size: 14px;
  font-weight: 580;
  letter-spacing: -0.18px;
}
.font-actions {
  grid-area: actions;
  gap: 0;
  justify-content: end;
  margin-right: -10px;
}
.font-actions .liked {
  color: var(--hot);
}
.font-actions .icon-btn:last-child svg {
  width: 19px;
  height: 19px;
}
.vf {
  background: var(--soft);
  border: 1px solid var(--edge);
  height: 19px;
  line-height: 17px;
  padding: 0 6px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.02em;
}
.specimen {
  grid-area: preview;
  min-height: 0;
}
.category {
  grid-area: cat;
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 430;
}
.src {
  grid-area: src;
  color: var(--muted);
  font-size: 13px;
  gap: 8px;
  white-space: nowrap;
}
.tag-space {
  grid-area: tags;
  display: flex;
  justify-content: end;
  align-items: center;
  gap: 5px;
  max-width: min(36cqw, 146px);
}
.tag {
  border-radius: 6px;
  padding: 3px 12px;
  color: color-mix(in srgb, var(--tag) 65%, var(--ink));
  background: color-mix(in srgb, var(--tag) 12%, transparent);
  font-size: 11.5px;
  font-weight: 510;
}
.grid .src {
  grid-area: cat;
  justify-self: start;
  pointer-events: none;
}
.grid .category {
  padding-left: 22px;
}
.rating {
  grid-area: stars;
  gap: 3px;
  justify-content: center;
  color: var(--muted);
}
.grid .rating,
.grid .src span,
.compact .rating,
.compact .src span {
  display: none;
}
.star {
  fill: #e9a549;
  color: #e9a549;
}
.list {
  gap: 12px;
}
.list .font {
  padding: 0 19px;
  height: 88px;
  grid-template-columns: minmax(162px, 1.25fr) minmax(0, 2fr) minmax(90px, 130px) 140px 109px 77px;
  grid-template-rows: 1fr 1fr;
  grid-template-areas: 'name preview tags src stars actions' 'cat preview tags src stars actions';
  column-gap: 13px;
}
.list .src {
  justify-content: center;
}
.list .font-label {
  align-self: end;
  margin-bottom: 2px;
}
.list .category {
  align-self: start;
  margin-top: 3px;
}
.compact {
  gap: 4px;
}
.compact .font {
  grid-template-columns: minmax(130px, 1fr) minmax(0, 2fr) 145px 120px 22px 65px;
  grid-template-areas: 'name preview cat tags src actions';
  height: 52px;
  padding: 0 16px;
  gap: 14px;
  border-radius: 7px;
}
.pager {
  margin: 12px 0 0;
  color: var(--dim);
  font-size: 12.5px;
}
.empty {
  padding: clamp(48px, 12vh, 130px) 0;
  align-items: center;
  text-align: center;
}
.empty .row {
  justify-content: center;
}
.empty p {
  color: var(--muted);
  max-width: 410px;
  line-height: 1.6;
  margin: -5px 0 8px;
}
.empty-type,
.color-demo {
  font:
    700 72px/1.2 Fraunces,
    serif;
  color: var(--hot);
  letter-spacing: -4px;
}
.color-demo {
  padding: 28px;
  border-radius: 9px;
  background: var(--surf);
  text-align: center;
}
.actions {
  gap: 4px;
}
.actions .btn {
  justify-content: flex-start;
}
@container (max-width:980px) {
  .list .font {
    grid-template-columns: minmax(160px, 1fr) minmax(0, 1.6fr) 98px 100px 64px;
    grid-template-areas: 'name preview tags stars actions' 'cat preview tags stars actions';
  }
  .list .src,
  .compact .src,
  .compact .tag-space {
    display: none;
  }
  .compact .font {
    grid-template-columns: minmax(170px, 1fr) minmax(0, 1.5fr) 130px 70px;
    grid-template-areas: 'name preview cat actions';
  }
  .controls {
    top: -24px;
  }
  .size,
  .color-trigger {
    padding: 0 12px;
    gap: 10px;
  }
  .preview select {
    margin: 0 10px;
  }
  .reset {
    margin: 0 0 0 9px;
  }
}
@container (max-width:755px) {
  .controls {
    position: static;
  }
  .preview {
    flex-wrap: wrap;
    row-gap: 7px;
  }
  .preview label {
    flex-basis: 100%;
    border-bottom: 1px solid var(--edge);
    padding-bottom: 8px;
  }
  .size {
    border-left: 0;
    padding-left: 4px;
    flex: 1;
  }
  .size input {
    flex: 1;
    min-width: 25px;
  }
  .list .tag-space,
  .compact .category {
    display: none;
  }
  .list .font {
    grid-template-columns: 145px minmax(0, 1fr) 90px 64px;
    grid-template-areas: 'name preview stars actions' 'cat preview stars actions';
  }
  .compact .font {
    grid-template-columns: minmax(140px, 1.2fr) minmax(0, 1fr) 62px;
    grid-template-areas: 'name preview actions';
  }
  .title-row {
    gap: 9px;
  }
  .filters {
    gap: 7px;
  }
}
@container (max-width:620px) {
  .list .font {
    padding: 0 12px;
    grid-template-columns: minmax(100px, 1fr) minmax(0, 1.2fr) 56px;
    grid-template-areas: 'name preview actions' 'cat preview actions';
    column-gap: 6px;
  }
  .list .rating,
  .list .vf,
  .compact .vf,
  .title-row .spacer,
  .filters .spacer {
    display: none;
  }
  .title-row h1 {
    max-width: 100%;
  }
  .title-row span {
    flex: 1;
    white-space: nowrap;
  }
  .title-row .sort {
    min-width: 100%;
  }
  .title-row .switch {
    margin-left: auto;
    margin-top: -45px;
  }
  .filter {
    padding: 5px 7px;
    max-width: min(155px, 100%);
  }
  .compact .font {
    padding: 0 10px;
    gap: 6px;
    grid-template-columns: minmax(105px, 1fr) minmax(0, 1fr) 60px;
  }
  .variable {
    margin-left: auto;
  }
  .family-name {
    font-size: 13px;
  }
  .category {
    font-size: 11.5px;
  }
  .size small,
  .size > span {
    display: none;
  }
  .size {
    gap: 5px;
    padding-right: 3px;
  }
  .preview select {
    max-width: 100px;
    margin: 0 5px;
    padding: 0;
    font-size: 12px;
  }
  .preview {
    padding: 8px;
  }
  .color-trigger {
    padding: 0 7px;
  }
  .color-trigger svg {
    display: none;
  }
  .reset {
    margin: 0 0 0 3px;
  }
}
</style>
