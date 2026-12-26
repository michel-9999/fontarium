import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api, clearFonts, notify, report } from './api'
import type { Library, Job, Group, Preferences, Query, Rule, Settings } from './types'
export type Editor = { group: Group; id?: number; rules?: Rule }
type Target = { auto?: number; field: 'tags' | 'collections'; id: number }
export type Selection = { ids: number[]; search?: never } | { search: Query; ids?: never }
export type PreferencesTab = 'General' | 'Sync' | 'Jobs' | 'Storage'
export const prefDefaults: Preferences = {
  text: 'Midnight',
  size: 54,
  style: '',
  fg: '',
  bg: '',
  sort: 'recent',
  layout: 'grid',
  theme: 'dark',
}
const key = 'fontarium.ui.v1'
function readPreferences(): Preferences {
  try {
    return { ...prefDefaults, ...JSON.parse(localStorage.getItem(key) || '{}') }
  } catch {
    return { ...prefDefaults }
  }
}
export const active = (job: Job) => ['running', 'queued'].includes(job.state)
export const useApp = defineStore('fontarium', () => {
  const username = ref(''),
    phase = ref<'loading' | 'login' | 'setup' | 'ready' | 'error'>('loading')
  const prefs = ref<Preferences>(readPreferences())
  watch(
    prefs,
    (v) => {
      try {
        localStorage.setItem(key, JSON.stringify(v))
      } catch {
        /* Private mode */
      }
    },
    { deep: true },
  )
  const lib = ref<Library>(),
    jobs = ref<Job[]>([]),
    settings = ref<Settings>(),
    revision = ref(0)
  const modal = ref<PreferencesTab>(),
    importOpen = ref(false),
    editor = ref<Editor>(),
    assign = ref<Target>()
  const exportRequest = ref<Selection>(),
    jobId = ref<number>(),
    drawer = ref(false)
  const running = computed(() => jobs.value.find(active)),
    reviews = computed(() => jobs.value.filter((j) => j.state === 'waiting_for_review'))
  let session = 0,
    seq = 0,
    polling = false
  async function refresh(increment = true) {
    const n = ++seq,
      id = session,
      l = await api<Library>('/library')
    if (n === seq && session === id) {
      lib.value = l
      if (increment) revision.value++
    }
  }
  async function getSettings() {
    const c = session,
      opts = await api<Settings>('/settings')
    if (session === c) settings.value = opts
  }
  async function loadJobs() {
    const id = session,
      items = await api<Job[]>('/jobs?limit=30')
    if (id !== session) return
    const changed = jobs.value.some((old) => {
      const job = items.find((r) => r.id === old.id)
      return job && active(old) && !active(job)
    })
    const progress = items.some(
      (j) => active(j) && j.done && j.done !== jobs.value.find((r) => r.id === j.id)?.done,
    )
    jobs.value = items
    if (changed || progress) {
      await refresh(false)
      if (changed) await getSettings()
    }
  }
  async function poll() {
    if (polling || phase.value !== 'ready' || document.hidden) return
    polling = true
    try {
      await loadJobs()
    } catch (e) {
      if (navigator.onLine && modal.value === 'Jobs') report(e)
    } finally {
      polling = false
    }
  }
  function showJobs(id?: number) {
    modal.value = 'Jobs'
    jobId.value = id
  }
  async function startJob(path: string, data: unknown = {}) {
    const { id } = await api<{ id: number }>(path, 'POST', data)
    showJobs(id)
    await Promise.all([loadJobs(), getSettings(), refresh(false)])
  }
  async function signIn(name: string) {
    const id = ++session
    phase.value = 'loading'
    username.value = name
    try {
      await Promise.all([refresh(), getSettings(), loadJobs()])
      if (session === id) phase.value = 'ready'
    } catch (e) {
      if (session === id) {
        phase.value = 'error'
        report(e)
      }
    }
  }
  function reset() {
    session++
    username.value = ''
    phase.value = 'login'
    lib.value = undefined
    settings.value = undefined
    modal.value = undefined
    editor.value = undefined
    assign.value = undefined
    jobs.value = []
    jobId.value = undefined
    importOpen.value = false
    drawer.value = false
    exportRequest.value = undefined
    clearFonts()
  }
  async function signOut() {
    await api('/auth/logout', 'POST', {})
    reset()
    notify('Signed out.')
  }
  function editTags(id: number) {
    assign.value = { field: 'tags', id }
  }
  function editCollections(id: number) {
    assign.value = { field: 'collections', id }
  }
  function download(id: number) {
    exportRequest.value = { ids: [id] }
  }
  return {
    username,
    phase,
    prefs,
    lib,
    jobs,
    revision,
    settings,
    modal,
    importOpen,
    editor,
    assign,
    exportRequest,
    jobId,
    drawer,
    running,
    reviews,
    refresh,
    getSettings,
    loadJobs,
    poll,
    showJobs,
    startJob,
    signIn,
    signOut,
    reset,
    editTags,
    editCollections,
    download,
  }
})
