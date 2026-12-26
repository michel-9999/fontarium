<script setup lang="ts">
import { computed, ref, onMounted, watch, nextTick } from 'vue'
import {
  Archive,
  Activity,
  Download,
  RefreshCw,
  HardDrive,
  Trash2,
  LogOut,
  Check,
  LoaderCircle,
  ChevronRight,
  FolderSearch,
} from 'lucide-vue-next'
import Dialog from './Dialog.vue'
import { active, useApp, type PreferencesTab } from './store'
import { api } from './api'
import { date, formatSize } from './rules'
import type { Job } from './types'
const a = useApp()
const tabs: PreferencesTab[] = ['General', 'Sync', 'Jobs', 'Storage']
const settings = computed(() => a.settings!)
const hours = ref(settings.value.sync_hours),
  inbox = ref(settings.value.inbox_enabled),
  enabled = ref(settings.value.sync_enabled)
const busy = ref(false),
  error = ref(''),
  confirmed = ref(''),
  next = ref<string | null>()
const choice = ref<Record<number, number>>({})
const usageLabels = {
  originals: 'Original files',
  previews: 'Preview cache',
  cache: 'Google Fonts cache',
  staging: 'Upload staging',
  free: 'Library space available',
}
const names = {
  inbox: 'Scan inbox',
  import: 'Import fonts',
  sync: 'Google Fonts sync',
  backup: 'Library backup',
  cleanup: 'Clear caches',
  export: 'Project export',
  integrity: 'Integrity check',
}
const current = computed(() => a.jobs.find((j) => j.id === a.jobId))
const syncJob = computed(() => a.jobs.find((j) => j.kind === 'sync' && active(j)))
const syncStatus = async () => {
  next.value = (await api<{ next_sync: string | null }>('/providers/google/status')).next_sync
}
async function request(fn: () => Promise<unknown>, message = '') {
  if (busy.value) return
  busy.value = true
  error.value = ''
  confirmed.value = ''
  try {
    await fn()
    confirmed.value = message
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Request failed.'
  } finally {
    busy.value = false
  }
}
watch(
  () => a.modal,
  (tab) => {
    error.value = ''
    confirmed.value = ''
    if (tab === 'Jobs') void a.poll()
    if (tab === 'Sync' || tab === 'Storage') {
      hours.value = settings.value.sync_hours
      enabled.value = settings.value.sync_enabled
      inbox.value = settings.value.inbox_enabled
      if (tab === 'Sync') void request(syncStatus)
    }
  },
)
onMounted(async () => {
  await request(async () => {
    await Promise.all([a.getSettings(), a.loadJobs(), syncStatus()])
  })
})
async function chooseJob(id?: number) {
  a.showJobs(id)
  await nextTick()
  document.querySelector('.prefs-body')?.closest('.modal-core')?.scrollTo(0, 0)
}
async function saveSettings() {
  await api('/settings', 'PATCH', {
    sync_hours: hours.value,
    sync_enabled: enabled.value,
    inbox_enabled: inbox.value,
  })
  await Promise.all([a.getSettings(), syncStatus()])
}
function runSync() {
  request(async () => {
    await api('/settings', 'PATCH', { sync_hours: hours.value })
    await a.startJob('/providers/google/sync')
  })
}
function maintain(kind: string) {
  if (
    kind === 'cleanup' &&
    !window.confirm(
      'Remove generated previews and stale staging files? Original fonts and your metadata are preserved.',
    )
  )
    return
  if (
    kind === 'backup' &&
    !window.confirm(
      'Create a backup containing your private database and original files? Make sure there is enough space on your backup volume.',
    )
  )
    return
  request(() => a.startJob('/maintenance/' + kind))
}
function stop(job: Job) {
  if (
    !window.confirm(
      'Cancel this job? Completed imports will remain in your library. Remaining review items will be discarded.',
    )
  )
    return
  request(async () => {
    await api('/jobs/' + job.id + '/cancel', 'POST', {})
    await a.loadJobs()
  }, 'Cancellation requested.')
}
async function resolve(job: Job, reviewId: number) {
  await api('/imports/' + job.id + '/resolve', 'POST', {
    review_id: reviewId,
    family_id: choice.value[reviewId] || null,
  })
  await Promise.all([a.loadJobs(), a.refresh()])
}
function close() {
  a.modal = undefined
  a.jobId = undefined
}
</script>
<template>
  <Dialog title="Settings & activity" width="640px" @close="close">
    <div class="stack prefs-body">
      <nav class="tabs">
        <button
          v-for="tab in tabs"
          :key="tab"
          class="tab"
          :class="{ active: a.modal === tab }"
          @click="tab === 'Jobs' ? chooseJob() : (a.modal = tab)"
        >
          {{ tab }}<small v-if="tab === 'Jobs' && a.reviews.length"> · {{ a.reviews.length }}</small>
        </button>
      </nav>
      <div v-if="a.modal === 'General'" class="stack">
        <section class="stack">
          <h3>Appearance</h3>
          <label class="form-label"
            >Theme<select v-model="a.prefs.theme" class="field">
              <option value="dark">Dark</option>
              <option value="light">Light</option>
              <option value="system">Match system</option>
            </select></label
          >
          <p class="muted">Theme, preview text and display preferences are saved in this browser.</p>
        </section>
        <hr />
        <section class="stack">
          <h3>Owner</h3>
          <div class="row">
            <strong class="truncate">{{ a.username }}</strong>
            <div class="spacer" />
            <button class="btn" :disabled="busy" @click="request(a.signOut)"><LogOut />Sign out</button>
          </div>
        </section>
        <hr />
        <div class="row wrap">
          <span>Fontarium {{ settings.version }}</span>
          <div class="spacer" />
          <a href="/fonts/Inter-OFL.txt" target="_blank" rel="noopener">Inter license</a
          ><a href="/fonts/Fraunces-OFL.txt" target="_blank" rel="noopener">Fraunces license</a>
        </div>
      </div>
      <form
        v-else-if="a.modal === 'Sync'"
        class="stack"
        @submit.prevent="request(saveSettings, 'Settings saved.')"
      >
        <div class="row wrap">
          <h3>Google Fonts</h3>
          <div class="spacer" />
          <span class="muted">{{ a.lib?.counts.google }} families</span>
        </div>
        <p class="notice">
          The initial sync mirrors the full Google Fonts repository and can download several gigabytes.
          Starting sync enables automatic updates. You can turn them off below.
        </p>
        <div class="rows">
          <div>
            <small>Last successful sync</small>
            <p>{{ date(settings.last_sync) }}</p>
          </div>
          <div>
            <small>Next scheduled sync</small>
            <p>{{ next ? date(next) : 'Off' }}</p>
          </div>
        </div>
        <div class="row wrap">
          <label class="row"><input v-model="enabled" type="checkbox" />Automatic sync</label>
          <div class="spacer" />
          <label class="row"
            >Every
            <input v-model.number="hours" type="number" min="1" max="8760" class="field hours" required />
            hours</label
          >
        </div>
        <p class="muted">
          Optional Google API enrichment is {{ settings.api_enabled ? 'configured' : 'off' }}. Repository sync
          works without a key.
        </p>
        <div class="row">
          <button v-if="syncJob" type="button" class="btn" @click="chooseJob(syncJob.id)">
            <LoaderCircle class="busy-icon" />View sync progress
          </button>
          <button
            v-else
            class="btn primary"
            type="button"
            :disabled="busy || !hours || hours < 1 || hours > 8760"
            @click="runSync"
          >
            <RefreshCw />Sync now
          </button>
        </div>
        <hr />
        <h3>Watched inbox</h3>
        <p class="muted">
          Copy files to the mounted inbox share. The scanner waits for files to stop changing and leaves
          originals in place.
        </p>
        <p v-if="!settings.inbox_available" class="notice">
          Mount a readable folder at /inbox to enable scanning.
        </p>
        <div class="row wrap">
          <label class="row"
            ><input v-model="inbox" type="checkbox" :disabled="!settings.inbox_available" />Scan
            automatically</label
          >
          <div class="spacer" />
          <button
            class="btn small"
            type="button"
            :disabled="busy || !settings.inbox_available"
            @click="maintain('inbox')"
          >
            <FolderSearch />Scan now
          </button>
        </div>
        <hr />
        <button class="btn" :disabled="busy" type="submit"><Check />Save settings</button>
      </form>
      <section v-else-if="a.modal === 'Storage'" class="stack">
        <div class="row">
          <h3>Storage</h3>
          <div class="spacer" />
          <button
            class="icon-btn"
            :disabled="busy"
            aria-label="Refresh disk usage"
            @click="request(a.getSettings)"
          >
            <RefreshCw />
          </button>
        </div>
        <div v-for="(label, k) in usageLabels" :key="k" class="row">
          <span class="muted">{{ label }}</span>
          <div class="spacer" />
          <span>{{ formatSize(settings.usage[k]) }}</span>
        </div>
        <hr />
        <h3>Maintenance</h3>
        <div class="row wrap">
          <button class="btn" :disabled="busy" @click="maintain('integrity')">
            <Activity />Check integrity</button
          ><button class="btn" :disabled="busy" @click="maintain('cleanup')">
            <Trash2 />Clean up caches
          </button>
        </div>
        <hr />
        <h3>Backup and restore</h3>
        <p class="muted">
          Make a private archive of your database, settings and original files. Download it from Jobs and keep
          a copy away from this server.
        </p>
        <button class="btn" :disabled="busy" @click="maintain('backup')"><Archive />Create backup</button>
        <div class="notice row">
          <HardDrive :size="18" />Stop the container before restoring. Follow the offline restore procedure in
          the deployment guide.
        </div>
      </section>
      <template v-else>
        <div class="row">
          <h3>Recent jobs</h3>
          <div class="spacer" />
          <button :disabled="busy" class="icon-btn" aria-label="Refresh jobs" @click="request(a.loadJobs)">
            <RefreshCw />
          </button>
        </div>
        <section v-if="current" class="stack job">
          <div class="row">
            <strong>{{ names[current.kind] }} #{{ current.id }}</strong>
            <div class="spacer" />
            <span :class="current.errors.length ? 'accent' : 'positive'">{{
              current.state.replaceAll('_', ' ')
            }}</span>
          </div>
          <p>{{ current.phase }}</p>
          <progress
            v-if="active(current)"
            :value="current.total ? current.done : undefined"
            :max="current.total || 1"
          />
          <small
            >{{ current.done }} {{ current.total ? 'of ' + current.total : '' }} processed ·
            {{ date(current.created) }}</small
          >
          <template v-if="current.state === 'waiting_for_review'">
            <div v-for="row in current.review" :key="row.id" class="stack">
              <strong>{{ row.name }}</strong>
              <p class="muted">Choose whether this import belongs to an existing family.</p>
              <div class="row">
                <select v-model="choice[row.id]" class="field" aria-label="Choose family">
                  <option :value="undefined">Choose…</option>
                  <option :value="0">Create separate family</option>
                  <option v-for="c in row.candidates" :key="c.id" :value="c.id">
                    {{ c.name }} · #{{ c.id }}
                  </option>
                </select>
                <button
                  class="btn"
                  :disabled="busy || choice[row.id] === undefined"
                  @click="request(() => resolve(current!, row.id))"
                >
                  Apply
                </button>
              </div>
            </div>
          </template>
          <div v-if="current.errors.length" class="errors">
            <p v-for="(v, i) in current.errors" :key="i">{{ v }}</p>
          </div>
          <details v-if="current.details.length">
            <summary>Job log</summary>
            <div class="logs">
              <p v-for="(v, i) in current.details" :key="i">{{ v }}</p>
            </div>
          </details>
          <div class="row wrap">
            <button
              v-if="active(current) || current.state === 'waiting_for_review'"
              class="btn danger"
              :disabled="busy"
              @click="stop(current)"
            >
              Cancel job
            </button>
            <button
              v-if="['failed', 'partially_succeeded', 'cancelled'].includes(current.state)"
              class="btn"
              :disabled="busy"
              @click="request(() => a.startJob('/jobs/' + current!.id + '/retry'))"
            >
              Retry
            </button>
            <a
              v-if="
                ['succeeded', 'partially_succeeded'].includes(current.state) &&
                ['export', 'backup'].includes(current.kind)
              "
              :href="'/api/v1/' + current.kind + 's/' + current.id + '/download'"
              class="btn primary"
              download
              ><Download />Download ZIP</a
            >
          </div>
        </section>
        <p v-if="!a.jobs.length" class="notice">
          No activity yet. Start a Google Fonts sync or import your first font.
        </p>
        <div class="job-list">
          <button
            v-for="j in a.jobs"
            :key="j.id"
            class="row"
            :class="{ chosen: j.id === current?.id }"
            @click="chooseJob(j.id)"
          >
            <LoaderCircle v-if="active(j)" class="busy-icon" :size="15" />
            <span
              >{{ names[j.kind] }} #{{ j.id }}<small>{{ date(j.created) }}</small></span
            >
            <div class="spacer" />
            <span :class="j.errors.length ? 'accent' : 'muted'">{{ j.state.replaceAll('_', ' ') }}</span
            ><ChevronRight :size="16" />
          </button>
        </div>
      </template>
      <p v-if="error" class="error notice alert" role="alert">{{ error }}</p>
      <p v-else-if="confirmed" class="positive">{{ confirmed }}</p>
    </div>
  </Dialog>
</template>
<style scoped>
.prefs-body {
  gap: 20px;
}
.hours {
  width: 85px;
}
progress {
  width: 100%;
  accent-color: var(--red);
}
.job {
  background: var(--bar);
  padding: 16px;
  border: 1px solid var(--edge);
  border-radius: 8px;
  overflow-wrap: anywhere;
}
.job-list button {
  border-top: 1px solid var(--line);
  width: 100%;
  text-align: left;
  padding: 10px 12px;
  font-size: 13px;
  border-radius: 6px;
}
.job-list small {
  display: block;
  color: var(--dim);
  margin-top: 4px;
}
.job-list button:hover,
.job-list .chosen {
  background: var(--soft);
}
.job-list .chosen {
  color: var(--hot);
}
.errors,
.logs {
  max-height: 160px;
  overflow: auto;
  line-height: 1.55;
  font-size: 13px;
  overflow-wrap: anywhere;
}
.errors {
  color: var(--hot);
}
.logs {
  padding: 10px 0;
  color: var(--muted);
}
</style>
