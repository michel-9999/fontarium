<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { ArrowLeft, ArrowUpRight, ChevronLeft, ChevronRight, Download, FileType, Folder, FolderPlus,
  Heart, PanelsTopLeft, PencilLine, Plus, Star, Settings2 } from 'lucide-vue-next'
import type { Family, Library, Permissions, DetailedFace } from './types'
import { api, clearFont, notify, report } from './api'
import { dateLabel, faceLabel, fontStyle, initialType, sizeLabel, supports, unsupported, useFace } from './studio'
import TypeControls from './TypeControls.vue'
import GlyphMap from './GlyphMap.vue'
import FaceRow from './FaceRow.vue'
import Dialog from './Dialog.vue'

const props = defineProps<{ familyId: number; library: Library; revision?: number }>()
const emit = defineEmits<{
  back: []
  refresh: []
  workbench: [familyId: number, faceId: number]
  'edit-tags': [id: number]
  'edit-collections': [id: number]
  download: [id: number]
}>()
const tabs = ['Overview', 'Styles', 'Glyphs', 'Metadata', 'License', 'Files', 'History'] as const
const tab = ref<typeof tabs[number]>('Overview')
const family = shallowRef<Family>()
const problem = ref('')
const busy = ref(false)
const modal = ref<'notes'|'edit'|'release'|null>(null)
const pendingRelease = ref(0)
const edit = ref({ notes:'', display_name:'', category:'' })
const permissions = ref<Permissions>({ preview: false, convert: false, export: false, commercial: false })
const decisions: Array<[keyof Permissions, string]> = [
  ['preview', 'Send font bytes to my browser for private previews'],
  ['convert', 'Create standalone preview files when conversion is required'],
  ['export', 'Include this release in project archives and specimen exports'],
  ['commercial', 'I have confirmed commercial use rights'],
]
const basis = ref('')
const faceId = ref(0)
const face = computed(() => family.value?.faces.find(f => f.id === faceId.value))
const styleOffset = ref(0)
const settings = ref(initialType())
const sample = ref('Night & day')
const size = ref(Math.max(28, Math.min(92, Math.floor(window.innerWidth / 9))))
const paragraphs = [
  'Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.',
  'Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat. Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur.',
  'Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum.',
  'Sed ut perspiciatis unde omnis iste natus error sit voluptatem accusantium doloremque laudantium, totam rem aperiam, eaque ipsa quae ab illo inventore veritatis et quasi architecto beatae vitae dicta sunt explicabo.',
  'Nemo enim ipsam voluptatem quia voluptas sit aspernatur aut odit aut fugit, sed quia consequuntur magni dolores eos qui ratione voluptatem sequi nesciunt.',
]
const paragraphCount = ref(3)
const paragraphSize = ref(20)
const visibleParagraphs = computed(() => paragraphs.slice(0, paragraphCount.value))
const paragraphMissing = computed(() => unsupported(face.value, visibleParagraphs.value.join(' ')))
const { name, problem: previewProblem } = useFace(() => face.value)
const specimen = computed(() => face.value ? fontStyle(name.value, face.value, settings.value) : {})
const missing = computed(() => unsupported(face.value, sample.value))
const tags = computed(() => props.library.tags.filter(tag => family.value?.tags.includes(tag.id)))
const collections = computed(() => props.library.collections.filter(c => family.value?.collections.includes(c.id)))
const permissionsDirty = computed(() => decisions.some(([key]) => permissions.value[key] !== family.value?.permissions[key]))
const heroText = computed(() => {
  const f = face.value
  if (!f) return ''
  if (supports(f, 65) && supports(f, 103)) return 'Ag'
  const first: string[] = []
  for (const [a,b] of f.coverage) {
    for(let i = Math.max(a,33); i <= b && first.length < 2; i++) {
      if (i < 0xd800 || i > 0xdfff) first.push(String.fromCodePoint(i))
    }
    if (first.length === 2) break
  }
  return first.join('')
})
const licenseUrl = computed(() => /^https?:\/\//i.test(family.value?.license_url || '') ? family.value?.license_url : '')
function selectFace(id: number) {
  faceId.value = id
  settings.value = initialType(face.value)
}
function inspect(id:number) {
  selectFace(id)
  tab.value = 'Overview'
}
function openEdit(key: 'notes'|'edit') {
  if (!family.value) return
  edit.value = { notes: family.value.notes || '', display_name: family.value.name, category: family.value.category }
  modal.value = key
}
async function mutate(path:string, body:unknown, message:string, invalidate = false) {
  if (busy.value) return
  busy.value = true
  try {
    await api(path, 'PATCH', body)
    if (invalidate) {
      family.value?.faces.forEach(clearFont)
      selectFace(0)
      basis.value = ''
    }
    modal.value = null
    await loadFamily()
    emit('refresh')
    notify(message)
  } catch (e) { report(e) }
  finally { busy.value = false }
}
function personal(body:unknown, success='Library updated') {
  return mutate('/fonts/' + props.familyId + '/personal', body, success)
}
function applyRights() {
  const f = family.value
  if (!f || !permissionsDirty.value || !basis.value.trim()) return
  return mutate('/releases/' + f.release_id + '/permissions',
    { ...permissions.value, basis: basis.value.trim() }, 'Permissions updated for this release', true)
}
let loadRevision = 0
async function loadFamily() {
  const rev = ++loadRevision
  try {
    const next = await api<Family>('/fonts/' + props.familyId)
    if (rev !== loadRevision) return
    const resetPermissions = !basis.value || next.release_id !== family.value?.release_id
    family.value = next
    if (resetPermissions) { permissions.value = { ...next.permissions }; basis.value = '' }
    problem.value = ''
    if (!face.value) {
      selectFace(next.preview_id ?? next.faces[0]?.id ?? 0)
      if (!face.value && next.faces.length) selectFace(next.faces[0].id)
      if (face.value && unsupported(face.value, sample.value)) sample.value = heroText.value || ''
      styleOffset.value = 0
    }
  } catch (e) { if (rev === loadRevision) problem.value = e instanceof Error ? e.message : 'Unable to open this family.' }
}
watch(() => [props.familyId, props.revision], () => { void loadFamily() }, { immediate: true })

// Show source metrics only where the font supplies usable values.
const rules = computed(() => {
  const meta = face.value?.metadata
  if (!meta || heroText.value !== 'Ag') return []
  const metric = meta.metrics as Record<string,number> | undefined
  const factor = 265 / Number(meta.units_per_em)
  if (!metric || !Number.isFinite(factor)) return []
  const values = [metric.sCapHeight, metric.sxHeight, 0, metric.sTypoDescender]
  let previous = 32
  return ['Cap height','x-height','Baseline','Descender'].flatMap((label,i)=>{
    const y = 233 - values[i] * factor
    if ((!values[i] && i !== 2) || !Number.isFinite(y) || y < previous + 14 || y>329) return []
    previous = y
    return [{ label, y }]
  })
})
function changeRelease() {
  return mutate('/fonts/' + props.familyId + '/preferred-release', { release_id: pendingRelease.value }, 'Active release changed', true)
}
function selectEvent(event:Event) {
  selectFace(Number((event.target as HTMLSelectElement).value))
}
function formatCoverage(f:DetailedFace) {
  return f.coverage.reduce((total,[a,b]) => total+b-a+1, 0).toLocaleString()
}
</script>

<template>
  <div class="family-page">
    <button class="family-back" type="button" @click="emit('back')"><ArrowLeft :size="17" />Back to library</button>
    <p v-if="problem" role="alert">{{ problem }} <button type="button" class="btn" @click="loadFamily">Retry</button></p>
    <p v-else-if="!family" role="status">Opening family…</p>
    <template v-else>
      <header class="family-heading">
        <div>
          <div class="title-line">
            <h1>{{ family.name }}</h1>
            <button type="button" :disabled="busy" class="icon-btn heart" :aria-pressed="family.favorite" aria-label="Favorite family" @click="personal({ favorite: !family.favorite })">
              <Heart :fill="family.favorite ? 'currentColor' : 'none'" :size="22" />
            </button>
          </div>
          <p>{{ [family.designer && 'By ' + family.designer, family.category, family.styles + (family.styles === 1 ? ' style' : ' styles'), family.source === 'google' ? 'Google Fonts' : 'My fonts'].filter(Boolean).join('   ·   ') }}</p>
        </div>
        <div class="family-actions">
          <button type="button" class="btn" @click="emit('edit-collections', family.id)"><FolderPlus :size="17" />Add to collection</button>
          <button type="button" class="btn primary" @click="family.permissions.export ? emit('download',family.id) : tab = 'License'">
            <Download :size="17" />{{ family.permissions.export ? 'Download family' : 'Review export rights' }}
          </button>
        </div>
      </header>
      <div class="family-tabs">
        <button v-for="item in tabs" :key="item" type="button" :aria-pressed="tab === item" @click="tab = item">{{ item }}</button>
      </div>
      <p v-if="family.missing" class="notice">This family is absent from the latest Google Fonts catalog. Its local releases are preserved.</p>

      <div v-if="tab === 'Glyphs' && face">
        <GlyphMap v-if="name" :face="face" :faces="family.faces" :specimen="specimen" @select="selectFace" />
        <p v-else>{{ previewProblem || 'Loading font…' }} <button v-if="previewProblem" type="button" class="btn" @click="tab = 'License'">Review license</button></p>
      </div>

      <div v-else class="family-grid">
        <div class="left-column">
          <template v-if="tab === 'Overview' && face">
            <div class="specimen-art">
              <div class="specimen-line"><span>SPECIMEN / {{ String(family.faces.indexOf(face)+1).padStart(2,'0') }}</span><span>{{ family.name }} · {{ face.style }}</span></div>
              <svg v-if="name && heroText" viewBox="0 0 793 340" role="img" :aria-label="'Specimen ' + heroText">
                <g v-for="r in rules" :key="r.label" font-size="11" fill="currentColor">
                  <line x1="25" :y1="r.y" x2="673" :y2="r.y" stroke="currentColor" opacity=".34" stroke-dasharray="4 5" />
                  <text x="768" :y="r.y+4" text-anchor="end">{{ r.label }}</text>
                </g>
                <g :style="specimen" fill="currentColor" font-size="265" text-anchor="middle" letter-spacing="-7">
                  <text x="385" y="233">{{ heroText }}</text>
                </g>
              </svg>
              <div v-else class="no-art">
                <span>{{ previewProblem || (name ? 'No encoded characters found.' : 'Loading font…') }}</span>
                <button v-if="previewProblem" type="button" class="btn" @click="tab = 'License'">Review license</button>
              </div>
              <button v-if="name" class="inspect" type="button" title="Inspect glyphs" aria-label="Inspect glyphs" @click="tab = 'Glyphs'"><ArrowUpRight :size="22" /></button>
            </div>

            <article class="panel family-card tester">
              <div class="tester-tools">
                <h2>Type tester</h2>
                <select :value="face.id" aria-label="Style" @change="selectEvent">
                  <option v-for="item in family.faces" :key="item.id" :value="item.id">{{ faceLabel(item, family.faces) }}</option>
                </select>
                <label><input v-model.number="size" type="range" min="14" max="164" aria-label="Test size"><output>{{ size }} px</output></label>
              </div>
              <textarea v-if="name" v-model="sample" :style="{...specimen, fontSize:size+'px'}" :spellcheck="false" aria-label="Custom preview text" rows="1" maxlength="1500" dir="auto" />
              <p v-else class="muted">{{ previewProblem || 'Loading font…' }}</p>
              <div class="tester-info">
                <span><PencilLine :size="14" />Click to edit text</span>
                <button v-if="family.preview_id !== face.id && name" type="button" @click="personal({preferred_face:face.id}, 'Preferred library face updated')">Set as library preview</button>
              </div>
              <p v-if="missing" class="warning">Fallback characters in this sample · {{ missing }}</p>
            </article>
            <article v-if="name" class="panel family-card paragraph-preview" aria-labelledby="paragraph-title">
              <div class="tester-tools">
                <h2 id="paragraph-title">Paragraph preview</h2>
                <select v-model.number="paragraphCount" aria-label="Paragraph count">
                  <option v-for="n in paragraphs.length" :key="n" :value="n">{{ n === 1 ? '1 paragraph' : n + ' paragraphs' }}</option>
                </select>
                <label>
                  <input v-model.number="paragraphSize" type="range" min="12" max="36" aria-label="Paragraph size">
                  <output>{{ paragraphSize }} px</output>
                </label>
              </div>
              <p v-if="paragraphMissing" class="warning">Fallback characters in this sample · {{ paragraphMissing }}</p>
              <div class="paragraph-text" lang="la" :style="{ ...specimen, fontSize: paragraphSize + 'px' }">
                <p v-for="(paragraph, index) in visibleParagraphs" :key="index">{{ paragraph }}</p>
              </div>
            </article>
            <article v-if="face.axes.length || face.features.length" class="panel family-card">
              <TypeControls v-model="settings" :face="face" />
            </article>
            <article v-if="family.description" class="panel family-card"><h2>About {{ family.name }}</h2><p class="prose">{{ family.description }}</p></article>
          </template>
          <article v-else-if="tab === 'Styles'" class="panel family-card">
            <div class="row"><h2>Styles</h2><span class="spacer" /><span class="muted">{{ family.faces.length }} faces</span></div>
            <input v-model="sample" class="style-input" type="text" aria-label="Sample text for all styles" maxlength="1500">
            <FaceRow v-for="entry in family.faces.slice(styleOffset,styleOffset+10)" :key="entry.id" :text="sample || family.name" :face="entry" :faces="family.faces" @select="inspect" />
            <footer v-if="family.faces.length>10" class="row">
              <button class="icon-btn" type="button" :disabled="!styleOffset" aria-label="Earlier styles" @click="styleOffset-=10"><ChevronLeft :size="18" /></button>
              <span>{{ styleOffset+1 }}–{{ Math.min(styleOffset+10,family.faces.length) }} of {{ family.faces.length }}</span>
              <button class="icon-btn" type="button" :disabled="styleOffset+10>=family.faces.length" aria-label="Later styles" @click="styleOffset+=10"><ChevronRight :size="18" /></button>
            </footer>
          </article>
          <article v-else-if="tab === 'Metadata' && face" class="panel family-card">
            <div class="tester-tools">
              <h2>Metadata</h2>
              <select :value="face.id" aria-label="Metadata style" @change="selectEvent">
                <option v-for="entry in family.faces" :key="entry.id" :value="entry.id">{{ faceLabel(entry, family.faces) }}</option>
              </select>
            </div>
            <dl>
              <template v-for="([key,val]) in [['Original family',family.original_name],['Designer',family.designer],['Foundry',family.foundry],['Version',family.version],['License',family.license],['Format',face.format],['Weight',face.weight],['Width class',face.width],['Collection index',face.index],['Embedding flags',face.fsType],['Unicode characters',formatCoverage(face)],['Scripts',face.scripts.join(', ')],['OpenType features',face.features.join(', ')],['Variable axes',face.axes.map(a=>a.tag).join(', ')],['Color font',face.color?'Yes':'No']]" :key="key">
                <dt>{{ key }}</dt><dd>{{ val === '' || val === null ? '—' : val }}</dd>
              </template>
            </dl>
            <details><summary>Original source metadata</summary><pre>{{ JSON.stringify(family.metadata,null,2) }}</pre></details>
            <details><summary>Technical face metadata</summary><pre>{{ JSON.stringify(face.metadata,null,2) }}</pre></details>
          </article>
          <article v-else-if="tab === 'License'" class="panel family-card license-card">
            <h2>License · {{ family.license || 'Unknown' }}</h2>
            <p class="prose">Set permissions for this release based on your license. Reviewing a checkbox does not grant additional rights. Copies already delivered to a browser cannot be recalled.</p>
            <a v-if="licenseUrl" :href="licenseUrl" rel="noopener noreferrer" target="_blank">Open the original license</a>
            <pre class="license-text">{{ family.license_text || 'No license document was supplied.' }}</pre>
            <p v-if="family.basis" class="prose">Decision on file · {{ family.basis }}</p>
            <form @submit.prevent="applyRights">
              <label v-for="[key,text] in decisions" :key="key" class="choice"><input v-model="permissions[key]" type="checkbox">{{ text }}</label>
              <label class="basis">Basis for this decision<input v-model="basis" type="text" required maxlength="500" placeholder="License name, receipt or agreement"></label>
              <button type="submit" class="btn primary" :disabled="!permissionsDirty || !basis.trim() || busy">Confirm permissions</button>
            </form>
          </article>
          <article v-else-if="tab === 'Files'" class="panel family-card">
            <h2>Original files</h2>
            <p class="prose">Retrieving your originals does not grant permission to redistribute them.</p>
            <div v-for="file in family.files" :key="file.id + file.name" class="file">
              <FileType :size="20" />
              <div><strong>{{ file.name }}</strong><p>{{ file.role }} · {{ file.format }} · {{ sizeLabel(file.size) }}</p>
                <code>SHA-256 {{ file.hash }}</code></div>
              <a class="icon-btn" :href="'/api/v1/files/'+file.id+'/download'" :aria-label="'Download '+file.name" download><Download :size="17" /></a>
            </div>
          </article>
          <article v-else-if="tab === 'History'" class="panel family-card">
            <h2>Release history</h2>
            <p class="prose">{{ family.source==='google'?'Google Fonts':'Personal upload' }} · Added {{ dateLabel(family.added) }}</p>
            <div v-for="release in family.releases" :key="release.id" class="release">
              <div>
                <strong>{{ release.version || 'Release #'+release.id }}</strong>
                <p>{{ dateLabel(release.created) }}</p><code>{{ release.revision }}</code>
              </div>
              <span v-if="release.active" class="flag">Active</span>
              <button v-else class="btn" type="button" @click="pendingRelease=release.id; modal='release'">Use release</button>
            </div>
          </article>
          <p v-else class="notice">No readable faces in this release. Review its original files.</p>
        </div>

        <aside class="panel family-card library-card">
          <div class="side-heading">
            <h2>In my library</h2>
            <button class="icon-btn" type="button" title="Edit my display name and category" aria-label="Edit my display name and category" @click="openEdit('edit')"><Settings2 :size="17" /></button>
          </div>
          <div class="side-group">
            <h3>My rating</h3>
            <div class="stars">
              <button v-for="i in 5" :key="i" type="button" :disabled="busy" :aria-pressed="i === family.rating" :aria-label="i === family.rating?'Clear rating':'Rate '+i+' stars'"
                @click="personal({rating:i===family.rating?null:i})">
                <Star :size="21" :class="{rated: i <= (family.rating || 0)}" />
              </button>
            </div>
            <div class="section-label"><h3>Tags</h3>
              <button class="icon-btn" type="button" aria-label="Edit tags" @click="emit('edit-tags',family.id)"><Plus :size="16" /></button>
            </div>
            <div class="family-tags">
              <span v-for="tag in tags" :key="tag.id" :style="{color: tag.color,backgroundColor:tag.color+'1a'}"><i />{{ tag.name }}</span>
              <button v-if="!tags.length" type="button" @click="emit('edit-tags',family.id)">Add a tag</button>
            </div>
          </div>
          <div class="side-group">
            <div class="section-label">
              <h3>Collections</h3>
              <button class="icon-btn" type="button" aria-label="Edit collections" @click="emit('edit-collections',family.id)"><Plus :size="16" /></button>
            </div>
            <div v-for="item in collections" :key="item.id" class="collection-item">
              <Folder :size="17" :color="item.color" />{{ item.name }}
            </div>
            <button v-if="!collections.length" type="button" class="add-item" @click="emit('edit-collections',family.id)">Add to a collection</button>
          </div>
          <div class="side-group notes">
            <div class="section-label">
              <h3>Notes</h3>
              <button class="icon-btn" type="button" aria-label="Edit notes" @click="openEdit('notes')"><PencilLine :size="16" /></button>
            </div>
            <button type="button" class="note-text" @click="openEdit('notes')">{{ family.notes || 'Add a note…' }}</button>
          </div>
          <button type="button" class="btn open-work" :disabled="!face?.preview" @click="face && emit('workbench',family.id,face.id)"><PanelsTopLeft :size="16" />Open in workbench</button>
        </aside>
      </div>
    </template>
    <Dialog v-if="modal" :title="modal === 'notes' ? 'Family notes' : modal === 'release' ? 'Change release' : 'Personal metadata'" @close="modal = null">
      <form v-if="modal==='notes'" id="family-form" @submit.prevent="personal({notes:edit.notes},'Notes saved')">
        <textarea v-model="edit.notes" class="field" aria-label="Notes" rows="6" maxlength="32000" placeholder="How would you use this font?" />
      </form>
      <form v-else-if="modal==='edit'" id="family-form" class="stack" @submit.prevent="personal({display_name:edit.display_name.trim(),category:edit.category.trim()})">
        <label class="form-label">Display name<input class="field" v-model="edit.display_name" required maxlength="150"></label>
        <label class="form-label">Category<input class="field" v-model="edit.category" list="family-categories" required maxlength="60"></label>
        <datalist id="family-categories"><option v-for="option in library.categories" :key="option" :value="option" /></datalist>
        <p class="muted">Original name · {{ family?.original_name }}</p>
      </form>
      <form v-else id="family-form" @submit.prevent="changeRelease">The selected release will become active. Your tags, notes and other releases will be preserved.</form>
      <template #footer><button type="button" class="btn" @click="modal = null">Cancel</button><button type="submit" class="btn primary" form="family-form" :disabled="busy">{{ modal==='release'?'Change release':'Save' }}</button></template>
    </Dialog>
  </div>
</template>

<style scoped>
.family-page{min-width:0;overflow-wrap:anywhere}
.family-back,.title-line,.family-actions,.family-heading,.family-tabs,.tester-tools,.tester-info,.tester-info span,.section-label,.side-heading,.stars,.family-tags,.collection-item,.choice{display:flex;align-items:center}
.family-back{gap:8px;color:var(--muted);font-size:13px;font-weight:470;margin:-5px 0 11px}
.family-back:hover{color:var(--ink)}
.family-heading{justify-content:space-between;gap:14px;flex-wrap:wrap}
.title-line{gap:12px}
h1{font-size:clamp(28px,2.4vw,36px);line-height:1.15}
.heart svg{width:21px;height:21px}
.heart[aria-pressed=true]{color:var(--hot)}
.family-heading p{margin-top:7px;color:var(--muted);white-space:pre-wrap}
.family-actions{flex-wrap:wrap;gap:12px}
.family-actions button{min-height:40px;padding-inline:19px}
.family-tabs{margin-top:11px;gap:33px;border-bottom:1px solid var(--line);overflow-x:auto;margin-bottom:21px}
.family-tabs button{font-weight:490;color:var(--muted);flex-shrink:0;padding:10px 0 8px;border-bottom:2px solid transparent}
.family-tabs button:hover{color:var(--ink)}
.family-tabs [aria-pressed=true]{color:var(--hot);font-weight:600;border-color:var(--hot)}
.notice{margin-bottom:20px}
.family-grid{display:grid;grid-template-columns: minmax(0,1fr) clamp(282px,29%,375px);gap:20px;align-items:start}
.left-column{display:grid;gap:20px;min-width:0;grid-template-columns:minmax(0,1fr)}
.family-card{padding:21px 23px}
.family-card h2{font-size:17px;font-weight:620;letter-spacing:-.3px}
.specimen-art{color:#301621;background:#f2adbd;min-height:215px;aspect-ratio:793/340;position:relative;overflow:hidden;border-radius:12px;width:100%;font-family:'DM Mono',ui-monospace,monospace}
.specimen-art svg{width:100%;height:100%;display:block}
.specimen-line{position:absolute;inset:20px 24px auto;display:flex;align-items:center;justify-content:space-between;gap:14px;font-size:12px;line-height:1.2}
.specimen-line span:first-child{letter-spacing:1px;flex-shrink:0}
.specimen-line span:last-child{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.no-art{position:absolute;inset:44px 25px;display:grid;align-content:center;justify-items:center;gap:20px;font:500 15px/1.5 Inter,sans-serif;text-align:center}
.inspect{position:absolute;left:15px;bottom:15px;width:36px;height:36px;display:grid;place-items:center}
.inspect:hover{background:#3016211a;border-radius:8px}
.inspect svg{width:22px;height:22px}
.tester,.paragraph-preview{padding-top:15px}
.paragraph-text{padding:19px 0 2px;color:var(--type);line-height:1.55;text-wrap:pretty}
.paragraph-text p+p{margin-top:16px}
.tester-tools{gap:17px;flex-wrap:wrap;padding-bottom:15px;border-bottom:1px solid var(--line)}
.tester-tools h2{margin-right:auto;font-size:16px}
.tester-tools label{display:flex;gap:13px;align-items:center;justify-content:flex-end;font-size:13px;color:var(--ui)}
.tester-tools input{max-width:95px}
.tester-tools output{min-width:44px;text-align:right;font-variant-numeric:tabular-nums}
.tester-tools select,.style-input,.basis input{border:1px solid var(--edge);background:var(--soft);border-radius:7px;padding:7px 10px;color:var(--ui);font-size:13px;max-width:100%}
.tester-tools select{min-width:125px;max-width:min(100%,240px)}
.tester textarea{background:transparent;display:block;width:100%;border:0;resize:vertical;color:var(--type);padding:10px 0;margin:7px 0;line-height:1.5;height:calc(1.55em + 20px);min-height:92px;text-align:center}
.tester-info{gap:12px;flex-wrap:wrap;justify-content:space-between;font-size:12px;color:var(--muted)}
.tester-info span{gap:8px}
.tester-info button{color:var(--hot)}
.warning{margin-top:11px;color:var(--hot);font-size:12px}
.library-card{display:flex;flex-direction:column;min-height:min(626px,80vh);padding-top:14px}
.side-heading,.section-label{justify-content:space-between;gap:10px}
.side-heading{padding-bottom:10px}
.side-heading button,.section-label button{margin-right:-7px}
.side-group{border-top:1px solid var(--line);padding:18px 0 23px}
.side-group h3{font-size:13px;font-weight:490;letter-spacing:0;color:var(--muted)}
.stars{gap:6px;margin:6px 0 15px}
.stars button{color:var(--dim);padding:2px}
.stars .rated{fill:#efb25c;color:#efb25c}
.stars button:hover{color:#efb25c}
.family-tags{flex-wrap:wrap;gap:8px;margin-top:6px}
.family-tags span{display:inline-flex;align-items:center;gap:7px;font-size:12.5px;font-weight:520;padding:5px 10px;border-radius:6px}
.family-tags i{width:6px;height:6px;border-radius:50%;background:currentColor;flex-shrink:0}
.family-tags button,.add-item{font-size:13px;color:var(--hot)}
.collection-item{gap:11px;min-height:33px}
.notes{flex:1}
.note-text{display:block;color:var(--ui);text-align:left;margin-top:10px;white-space:pre-wrap;line-height:1.55;width:100%}
.open-work{width:100%;min-height:41px}
.style-input{margin:18px 0;width:100%}
.file,.release{display:flex;gap:14px;align-items:center;border-top:1px solid var(--line);padding:21px 0}
.file>div,.release>div{flex:1;min-width:0}
.file p,.release p{font-size:13px;color:var(--muted);margin:7px 0}
.file strong,.release strong{font-weight:570}
code{font-size:12px;color:var(--muted);word-break:break-all}
.flag{color:var(--green)}
.prose{line-height:1.6;color:var(--ui);margin:14px 0;white-space:pre-line}
dl{display:grid;grid-template-columns:minmax(90px,31%) minmax(0,1fr)}
dt,dd{padding:15px 3px;border-bottom:1px solid var(--line);margin:0}
dt{color:var(--muted)}
details{margin-top:15px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:430px;overflow:auto;line-height:1.5;padding:16px;background:var(--bar);font-size:12px;border:1px solid var(--line);border-radius:8px}
.license-text{max-height:270px}
.choice{gap:11px;align-items:baseline;color:var(--ui);margin:13px 0}
.basis,.basis input{display:block;width:100%;margin:12px 0}
.basis{margin-top:20px}
@media(min-width:1450px){.tester textarea{height:calc(1.6em + 22px)}}
@media(max-width:1120px){.family-card{padding:16px}.family-grid,.left-column{gap:15px}.specimen-line{inset:15px 16px auto;font-size:11px}.tester-tools{gap:10px}.tester-tools label{margin-left:auto}.family-tabs{gap:24px}}
@media(max-width:940px){.family-grid{grid-template-columns:minmax(0,1fr)}.library-card{min-height:0}}
@media(max-width:640px){.family-back{margin-top:0}.family-heading p{font-size:12px}.family-actions{gap:8px}.family-actions button{font-size:12px;padding:7px 9px}.family-tabs{gap:19px}.tester-tools select{min-width:0}.tester-tools input{max-width:110px}.family-grid{gap:14px}.family-card{padding:14px}.specimen-line{font-size:10px}.specimen-art{min-height:177px}.inspect{bottom:4px;left:6px}.file,.release{gap:8px}.file .lucide-file-type{display:none}}
</style>
