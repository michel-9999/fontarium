<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, watch, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Archive,
  ArrowRight,
  ChevronRight,
  Clock3,
  Folder,
  Globe,
  HardDrive,
  Heart,
  History,
  LibraryBig,
  LoaderCircle,
  Menu,
  Moon,
  PanelTop,
  Plus,
  RefreshCw,
  Search,
  Settings,
  Sun,
  Tags,
  Upload,
  X,
  Sparkles,
  Pencil,
} from 'lucide-vue-next'
import { api, ApiError, report, toast } from './api'
import { useApp } from './store'
import { orderCollections, scopes, date } from './rules'
import Login from './Login.vue'
import Brand from './Brand.vue'
import AppDialogs from './AppDialogs.vue'
const app = useApp(),
  route = useRoute(),
  router = useRouter()
const media = window.matchMedia('(prefers-color-scheme: light)'),
  system = ref(media.matches)
const light = computed(() => app.prefs.theme === 'light' || (app.prefs.theme === 'system' && system.value))
function handleTheme() {
  system.value = media.matches
}
watchEffect(() => document.body.classList.toggle('theme-light', light.value))
function toggleTheme() {
  app.prefs.theme = light.value ? 'dark' : 'light'
}
const nav = {
  all: LibraryBig,
  google: Globe,
  local: HardDrive,
  favorites: Heart,
  recent: History,
  untagged: Tags,
  archived: Archive,
}
const shelf = computed(() => (route.name === 'workbench' ? '' : String(route.query.scope || 'all')))
const main = ref<HTMLElement>(),
  searchBox = ref<HTMLInputElement>(),
  q = ref(''),
  showTags = ref(false)
const now = ref(Date.now()),
  offline = ref(!navigator.onLine)
const collections = computed(() => orderCollections(app.lib?.collections || []))
const syncLabel = computed(() => {
  if (app.running) return app.running.kind === 'sync' ? 'Syncing fonts…' : 'Activity in progress'
  if (app.reviews.length) return 'Review imports'
  const last = app.lib?.last_sync
  if (!last) return 'Sync Google Fonts'
  const mins = Math.floor((now.value - Date.parse(last)) / 60000)
  if (mins < 1) return 'Synced just now'
  return (
    'Synced ' +
    (mins < 60
      ? mins + ' min'
      : mins < 1440
        ? Math.floor(mins / 60) + ' h'
        : Math.floor(mins / 1440) + ' d') +
    ' ago'
  )
})
const initials = computed(() => app.username.slice(0, 2).toUpperCase())
let debounce: number,
  interval: number,
  nextPoll = 0
watch([() => app.modal, () => app.running?.id], () => {
  nextPoll = 0
})
watch(
  () => route.fullPath,
  () => {
    app.drawer = false
    if (main.value) main.value.scrollTop = 0
    clearTimeout(debounce)
    q.value = String(route.query.q || '')
  },
  { immediate: true },
)
function clearSearch() {
  q.value = ''
  search()
}
function search() {
  clearTimeout(debounce)
  debounce = window.setTimeout(
    () =>
      router.replace({
        name: 'library',
        query: {
          ...(route.name === 'library' ? route.query : {}),
          q: q.value.trim() || undefined,
          page: undefined,
        },
      }),
    250,
  )
}
function navigate(scope = 'all') {
  router.push({ name: 'library', query: { scope: scope === 'all' ? undefined : scope } })
  app.drawer = false
}
function family(id: number) {
  router.push({ name: 'family', params: { id }, query: route.name === 'library' ? route.query : {} })
}
function back() {
  router.push({ name: 'library', query: route.name === 'family' ? route.query : {} })
}
function workbench(id?: number, faceId?: number) {
  router.push({ name: 'workbench', query: { family: id || undefined, face: faceId || undefined } })
}
const screenProps = computed(() => {
  if (route.name === 'family')
    return { familyId: Number(route.params.id), library: app.lib, revision: app.revision }
  if (route.name === 'workbench')
    return {
      familyId: Number(route.query.family) || undefined,
      faceId: Number(route.query.face) || undefined,
    }
  return {}
})
function signedOut() {
  app.reset()
  navigate()
}
async function init() {
  app.phase = 'loading'
  try {
    const status = await api<{ initialized: boolean }>('/setup/status')
    if (!status.initialized) {
      app.phase = 'setup'
      return
    }
    const owner = await api<{ username: string }>('/auth/me')
    await app.signIn(owner.username)
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) app.phase = 'login'
    else {
      app.phase = 'error'
      report(e)
    }
  }
}
function keypress(e: KeyboardEvent) {
  if (app.phase !== 'ready' || document.querySelector('dialog[open]')) return
  if (e.key === 'Escape') app.drawer = false
  if (
    (e.key === '/' && !(e.target as HTMLElement).closest('input,textarea,select,[contenteditable]')) ||
    ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k')
  ) {
    e.preventDefault()
    searchBox.value?.focus()
    searchBox.value?.select()
  }
}
function network() {
  offline.value = !navigator.onLine
  nextPoll = 0
}
onMounted(() => {
  init()
  media.addEventListener('change', handleTheme)
  window.addEventListener('keydown', keypress)
  window.addEventListener('session-ended', signedOut)
  window.addEventListener('online', network)
  window.addEventListener('offline', network)
  interval = window.setInterval(() => {
    now.value = Date.now()
    if (now.value >= nextPoll) {
      nextPoll = now.value + (app.running || app.modal === 'Jobs' ? 2000 : 15000)
      void app.poll()
    }
  }, 1000)
})
onUnmounted(() => {
  clearInterval(interval)
  clearTimeout(debounce)
  media.removeEventListener('change', handleTheme)
  window.removeEventListener('keydown', keypress)
  window.removeEventListener('session-ended', signedOut)
  window.removeEventListener('online', network)
  window.removeEventListener('offline', network)
})
</script>
<template>
  <div v-if="['loading', 'error'].includes(app.phase)" class="startup stack">
    <Brand /><LoaderCircle v-if="app.phase === 'loading'" class="busy-icon" />
    <template v-else
      ><p>Could not reach the library.</p>
      <button class="btn" @click="init">Try again<ArrowRight /></button
    ></template>
  </div>
  <Login v-else-if="app.phase !== 'ready'" :setup="app.phase === 'setup'" @signed-in="app.signIn" />
  <div v-else-if="app.lib" class="shell">
    <div v-if="app.drawer" class="scrim" @click="app.drawer = false" />
    <aside class="rail" :class="{ reveal: app.drawer }">
      <button class="home" aria-label="Fontarium home" @click="navigate()"><Brand /></button>
      <nav class="rail-scroll" aria-label="Font library">
        <section>
          <h3>Library</h3>
          <button
            v-for="(ic, k) in nav"
            :key="k"
            class="entry"
            :class="{ current: shelf === k }"
            @click="navigate(k)"
          >
            <component :is="ic" /><span>{{ scopes[k] }}</span
            ><small v-if="k !== 'untagged' && k !== 'recent'">{{ (app.lib.counts[k] || 0).toLocaleString() }}</small>
          </button>
        </section>
        <section>
          <h3>
            Collections<button aria-label="New collection" @click="app.editor = { group: 'collections' }">
              <Plus />
            </button>
          </h3>
          <button v-if="!collections.length" class="new" @click="app.editor = { group: 'collections' }">
            Create a collection
          </button>
          <div v-for="{ item, depth } in collections" :key="item.id" class="group-link">
            <button
              class="entry"
              :class="{ current: shelf === 'collection.' + item.id }"
              :style="{ paddingLeft: 12 + Math.min(depth, 4) * 10 + 'px' }"
              :title="item.name"
              @click="navigate('collection.' + item.id)"
            >
              <Folder :style="{ color: item.color }" /><span class="truncate">{{ item.name }}</span
              ><small>{{ item.count }}</small>
            </button>
            <button
              class="edit-group"
              :aria-label="'Edit collection ' + item.name"
              @click="app.editor = { group: 'collections', id: item.id }"
            >
              <Pencil />
            </button>
          </div>
          <div v-for="item in app.lib.smart" :key="'s' + item.id" class="group-link">
            <button
              class="entry"
              :class="{ current: shelf === 'smart.' + item.id }"
              :title="item.name"
              @click="navigate('smart.' + item.id)"
            >
              <Sparkles /><span class="truncate">{{ item.name }}</span>
            </button>
            <button
              class="edit-group"
              :aria-label="'Edit smart collection ' + item.name"
              @click="app.editor = { group: 'smart-collections', id: item.id }"
            >
              <Pencil />
            </button>
          </div>
        </section>
        <section>
          <h3>
            Tags<button aria-label="New tag" @click="app.editor = { group: 'tags' }"><Plus /></button>
          </h3>
          <button v-if="!app.lib.tags.length" class="new" @click="app.editor = { group: 'tags' }">
            Create a tag
          </button>
          <div
            v-for="item in app.lib.tags.slice(0, showTags ? undefined : 5)"
            :key="item.id"
            class="group-link"
          >
            <button
              class="entry"
              :class="{ current: shelf === 'tag.' + item.id }"
              :title="item.description || item.name"
              @click="navigate('tag.' + item.id)"
            >
              <i :style="{ backgroundColor: item.color }" /><span class="truncate">{{ item.name }}</span>
            </button>
            <button
              class="edit-group"
              :aria-label="'Edit tag ' + item.name"
              @click="app.editor = { group: 'tags', id: item.id }"
            >
              <Pencil />
            </button>
          </div>
          <button v-if="app.lib.tags.length > 5" class="new" @click="showTags = !showTags">
            {{ showTags ? 'Fewer tags' : 'View all tags' }}<ChevronRight :size="14" />
          </button>
        </section>
      </nav>
      <div class="rail-foot">
        <button
          class="entry"
          :title="'Last sync · ' + date(app.lib.last_sync)"
          @click="
            app.running || app.reviews.length || app.lib.last_sync ? app.showJobs() : (app.modal = 'Sync')
          "
        >
          <RefreshCw :class="{ 'busy-icon': app.running }" /><span class="sync-title">{{ syncLabel }}</span>
        </button>
        <button class="entry" @click="app.modal = 'General'"><Settings /><span>Settings</span></button>
      </div>
    </aside>
    <div class="workspace">
      <header class="topbar row">
        <button class="icon-btn open-drawer" aria-label="Open navigation" @click="app.drawer = true">
          <Menu />
        </button>
        <div class="search row">
          <Search :size="17" />
          <input
            ref="searchBox"
            v-model="q"
            type="search"
            aria-label="Search fonts, designers or tags"
            placeholder="Search fonts, designers or tags…"
            maxlength="160"
            @input="search"
            @keydown.esc="clearSearch"
          />
          <button
            v-if="q"
            class="icon-btn"
            aria-label="Clear search"
            @click="clearSearch"
          >
            <X /></button
          ><kbd v-else>Ctrl K</kbd>
        </div>
        <div class="spacer" />
        <button
          class="btn ghost work-link"
          :class="{ selected: route.name === 'workbench' }"
          aria-label="Workbench"
          @click="workbench()"
        >
          <PanelTop /><span>Workbench</span>
        </button>
        <div class="divider" />
        <button class="icon-btn toggle" :aria-label="light ? 'Dark mode' : 'Light mode'" @click="toggleTheme">
          <Moon v-if="light" /><Sun v-else />
        </button>
        <button class="btn primary import-button" aria-label="Import fonts" @click="app.importOpen = true">
          <Upload /><span>Import fonts</span>
        </button>
        <button
          class="avatar"
          :title="app.username"
          aria-label="Account and settings"
          @click="app.modal = 'General'"
        >
          {{ initials }}
        </button>
        <button class="icon-btn mobile-activity" aria-label="Jobs" @click="app.showJobs()"><Clock3 /></button>
      </header>
      <div v-if="offline" class="notice alert">
        Offline. Reconnect to the local network to reach your library.
      </div>
      <main ref="main">
        <RouterView v-slot="{ Component }">
          <component
            :is="Component"
            :key="route.name === 'workbench' ? route.fullPath : route.path"
            v-bind="screenProps"
            @back="back"
            @open-family="family"
            @workbench="workbench"
            @refresh="app.refresh()"
            @edit-tags="app.editTags"
            @edit-collections="app.editCollections"
            @download="app.download"
          />
        </RouterView>
      </main>
    </div>
    <AppDialogs />
  </div>
  <div v-if="toast" class="toast row" :class="{ error: toast.error }" role="status">
    {{ toast.message }}<button class="icon-btn" aria-label="Dismiss" @click="toast = null"><X /></button>
  </div>
</template>
<style scoped>
.startup {
  height: 100%;
  align-items: center;
  justify-content: center;
  gap: 24px;
}
.shell {
  display: flex;
  height: 100%;
}
.workspace {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
main {
  overflow: auto;
  flex: 1;
  min-height: 0;
  min-width: 0;
  padding: 30px 34px 40px;
}
.rail {
  display: flex;
  flex-direction: column;
  flex: 0 0 224px;
  min-height: 0;
  background: var(--side);
  border-right: 1px solid var(--line);
  position: relative;
}
.home {
  display: flex;
  height: 69px;
  flex-shrink: 0;
  align-items: center;
  padding-left: 23px;
}
.rail-scroll {
  overflow: auto;
  flex: 1;
  min-height: 0;
  padding: 0 13px;
}
.rail-scroll section {
  position: relative;
  padding: 16px 0;
}
.rail-scroll section + section:before,
.rail-foot:before {
  content: '';
  position: absolute;
  inset: 0 11px auto;
  height: 1px;
  background: var(--line);
}
.rail h3 {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0 10px 6px 12px;
  color: var(--dim);
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 1.45px;
  text-transform: uppercase;
  min-height: 25px;
}
.rail h3 button,
.edit-group {
  display: grid;
  place-items: center;
  width: 25px;
  height: 25px;
  border-radius: 6px;
  color: var(--muted);
}
.rail h3 button:hover,
.edit-group:hover {
  background: var(--select);
  color: var(--ink);
}
.rail h3 svg {
  width: 16px;
  height: 16px;
}
.entry,
.new {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 13px 8px 12px;
  border-radius: 7px;
  width: 100%;
  height: 36px;
  font-weight: 450;
  color: var(--ui);
  margin: 3px 0;
  text-align: left;
}
.entry > span {
  flex: 1;
}
.entry svg {
  width: 17px;
  height: 17px;
  color: var(--muted);
}
.entry small {
  font-size: 12px;
  color: var(--dim);
  font-weight: 500;
}
.entry.current {
  background: var(--active);
  color: var(--hot);
  font-weight: 605;
}
.entry.current svg,
.entry.current small {
  color: inherit;
}
.entry:not(.current):hover,
.new:hover {
  background: var(--soft);
  color: var(--ink);
}
.entry i {
  height: 9px;
  width: 9px;
  border-radius: 50%;
  margin: 0 4px;
  flex-shrink: 0;
}
.group-link {
  position: relative;
}
.edit-group {
  position: absolute;
  right: 5px;
  top: 5px;
  visibility: hidden;
}
.edit-group svg {
  width: 14px;
  height: 14px;
}
.group-link:hover .edit-group,
.group-link:focus-within .edit-group {
  visibility: visible;
}
.group-link:hover .entry small,
.group-link:focus-within .entry small {
  display: none;
}
.group-link:is(:hover, :focus-within) .entry {
  padding-right: 33px;
}
.new {
  font-size: 13px;
  color: var(--dim);
  gap: 4px;
}
.rail-foot {
  padding: 10px 0 12px;
  margin: 0 13px;
  position: relative;
}
.rail-foot .entry {
  margin: 2px 0;
}
.sync-title {
  font-size: 12.5px;
  color: var(--muted);
}
.topbar {
  padding: 0 34px;
  height: 69px;
  flex-shrink: 0;
  border-bottom: 1px solid var(--line);
  gap: 13px;
}
.search {
  width: min(486px, 47%);
  background: var(--bar);
  color: var(--dim);
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 0 10px 0 13px;
  height: 40px;
}
.search:focus-within {
  border-color: var(--hot);
}
.search input {
  flex: 1;
  outline: none;
  border: none;
  background: none;
  width: 100%;
  height: 38px;
  color: var(--ink);
  font-weight: 410;
}
.search kbd {
  font:
    500 11.5px Inter,
    sans-serif;
  background: var(--soft);
  border: 1px solid var(--edge);
  color: var(--muted);
  padding: 3px 6px;
  border-radius: 5px;
  white-space: nowrap;
}
.topbar .btn {
  font-size: 14px;
  font-weight: 550;
}
.topbar .btn.primary {
  font-size: 13.5px;
  padding: 8px 12px;
}
.divider {
  height: 23px;
  width: 1px;
  background: var(--edge);
}
.toggle svg {
  width: 19px;
  height: 19px;
  color: var(--ui);
}
.avatar {
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 610;
  background: color-mix(in srgb, var(--hot) 13%, var(--surf));
  border: 1px solid color-mix(in srgb, var(--hot) 25%, var(--edge));
  color: color-mix(in srgb, var(--hot) 35%, var(--ink));
}
.open-drawer,
.mobile-activity {
  display: none;
}
.toast {
  position: fixed;
  bottom: 22px;
  left: 50%;
  transform: translateX(-50%);
  background: var(--surf);
  box-shadow: 0 8px 40px #0005;
  border: 1px solid var(--edge);
  border-radius: 10px;
  padding: 9px 10px 9px 18px;
  font-size: 14px;
  max-width: min(500px, 90vw);
  z-index: 100;
  overflow-wrap: anywhere;
}
@media (hover: none) {
  .edit-group {
    visibility: visible;
  }
  .group-link .entry {
    padding-right: 34px;
  }
  .group-link small {
    display: none;
  }
}
@media (max-width: 1150px) {
  main {
    padding: 24px;
  }
  .topbar {
    padding: 0 24px;
    gap: 9px;
  }
  .rail {
    flex-basis: 213px;
  }
}
@media (max-width: 950px) {
  .rail {
    position: fixed;
    inset: 0 auto 0 0;
    width: 235px;
    transform: translateX(-105%);
    visibility: hidden;
    z-index: 25;
  }
  .rail.reveal {
    transform: none;
    visibility: visible;
  }
  .scrim {
    position: fixed;
    inset: 0;
    background: #0008;
    z-index: 24;
  }
  .open-drawer {
    display: flex;
  }
}
@media (max-width: 700px) {
  main {
    padding: 20px 14px;
  }
  .topbar {
    padding: 0 10px;
    height: 59px;
    gap: 6px;
  }
  .topbar .btn {
    padding: 8px;
  }
  .search {
    flex: 1;
    height: 38px;
    padding: 0 8px;
    gap: 5px;
  }
  .topbar :is(kbd, .spacer, .avatar, .divider, .btn span) {
    display: none;
  }
  .topbar .btn.primary {
    padding: 8px 10px;
  }
  .topbar .icon-btn {
    width: 30px;
  }
  .mobile-activity {
    display: flex;
  }
}
@media (max-width: 425px) {
  .mobile-activity {
    display: none;
  }
}
</style>
