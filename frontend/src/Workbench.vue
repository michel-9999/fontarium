<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { ArrowUpRight, Bookmark, BookmarkPlus, Check, ChevronDown, ChevronLeft, ChevronRight, CodeXml,
  Download, Image as ImageIcon, Maximize, Minimize, Monitor, RotateCcw, Trash2 } from 'lucide-vue-next'
import TypeControls from './TypeControls.vue'
import WorkbenchSuggestion from './WorkbenchSuggestion.vue'
import Dialog from './Dialog.vue'
import { faceLabel, dateLabel } from './studio'
import { IDS, swatches, type Mode } from './workbenchModel'
import { useEditor } from './workbenchEditor'
const props = defineProps<{ familyId?:number; faceId?:number }>()
defineEmits<{ back:[]; 'open-family':[id:number] }>()
const { study,active,starting,busy,error,modal,mainSvg,enlarged,finder,q,offset,searching,presets,
  selectedPreset,presetName,toDelete,label,layer,layerNames,background,current,face,panels,issues,
  exportProblem,suggestions,bootstrap,changeMode,changeStyle,chooseFamily,customBackground,copyCss,exportImage,
  openPresets,loadPreset,savePreset,deletePreset } = useEditor(props.familyId,props.faceId)
function escape(e:KeyboardEvent) { if(e.key==='Escape' && !modal.value) enlarged.value=false }
onMounted(()=>document.addEventListener('keydown',escape))
onUnmounted(()=>document.removeEventListener('keydown',escape))
const extra = [
  { key:'spacing', label:'Word spacing', min:-6, max:42, step:1, unit:'px' },
  { key:'leading', label:'Line height', min:.6, max:3, step:.01, unit:'' },
  { key:'y', label:'First baseline', min:0, max:456, step:1, unit:'px' },
  { key:'outline', label:'Outline', min:0, max:8, step:.25, unit:'px' },
  { key:'shadow', label:'Shadow blur', min:0, max:24, step:1, unit:'px' },
] as const
function openChooser() {q.value='';offset.value=0;modal.value='choose'}
</script>

<template>
  <div class="studio">
    <header class="studio-heading">
      <h1>Workbench</h1>
      <button class="preset-label" type="button" :disabled="busy" @click="openPresets"><Bookmark :size="16" /><span class="truncate">{{ label }}</span><ChevronDown :size="15" /></button>
      <div class="studio-actions">
        <button type="button" class="btn" :disabled="!face || busy" @click="presetName=label;modal='save'"><BookmarkPlus :size="16" />Save preset</button>
        <button type="button" class="btn primary" :disabled="!face || busy" @click="modal='export'"><Download :size="16" />Export</button>
      </div>
    </header>

    <p v-if="starting" role="status">Preparing canvas…</p>
    <p v-else-if="error" class="notice alert">{{ error }} <button type="button" class="btn" @click="bootstrap">Retry</button></p>
    <div v-else-if="!current || !face" class="panel empty-work">
      <Monitor :size="34" /><h2>Start with a typeface</h2>
      <p class="muted">Import fonts or sync Google Fonts to try your own typography here.</p>
      <button class="btn" type="button" @click="$emit('back')">Back to library</button>
    </div>
    <div v-else class="editor-grid">
      <section>
        <div class="canvas panel" :class="{enlarged}">
          <div class="canvas-top">
            <Monitor :size="17" />
            <select aria-label="Layout" :value="study.mode" @change="changeMode(($event.target as HTMLSelectElement).value as Mode)">
              <option value="title">Title screen</option>
              <option value="pair">Font pairing</option>
              <option value="compare">Compare</option>
            </select>
            <small>16:9</small>
            <div class="spacer" />
            <button type="button" class="background-button" aria-label="Background" @click="modal='background'"><ImageIcon :size="16" /><span>Background</span><ChevronDown :size="15" /></button>
            <button class="icon-btn" type="button" :aria-label="enlarged?'Exit large canvas':'Enlarge canvas'" @click="enlarged=!enlarged">
              <Minimize v-if="enlarged" /><Maximize v-else />
            </button>
          </div>

          <svg ref="mainSvg" class="stage" viewBox="0 0 810 455.625" role="img" aria-label="Live typography preview">
            <defs>
              <linearGradient v-for="i in IDS" :id="'tone'+i" :key="i">
                <stop offset="0%" :stop-color="study.layers[i].color" />
                <stop offset="100%" :stop-color="study.layers[i].end" />
              </linearGradient>
              <filter v-for="i in IDS" :id="'shade'+i" :key="'shade'+i" x="-80%" y="-80%" width="260%" height="260%">
                <feDropShadow dx="0" dy="2" :stdDeviation="study.layers[i].shadow/2" flood-color="#000000" flood-opacity=".65" />
              </filter>
              <clipPath id="left-pane"><rect width="405" height="456" /></clipPath>
              <clipPath id="right-pane"><rect x="405" width="405" height="456" /></clipPath>
            </defs>
            <rect width="810" height="456" :fill="study.bg" />
            <image v-if="background" :href="background" width="810" height="456" preserveAspectRatio="xMidYMid slice" />
            <line v-if="study.mode==='compare'" x1="405" x2="405" y1="26" y2="430" stroke="#96959e" opacity=".5" />
            <template v-for="(sample,i) in study.layers" :key="i">
              <text data-helper="" :data-measure="i" opacity="0" :style="panels[i].applied" style="white-space:pre" />
              <g v-if="panels[i].name" :data-layer="i" :style="panels[i].applied"
                 :fill="sample.gradient?'url(#tone'+i+')':sample.color"
                 :filter="sample.shadow?'url(#shade'+i+')':undefined"
                 :stroke="sample.outline?'#151320':'none'" :stroke-width="sample.outline"
                 :text-anchor="sample.alignment==='center'?'middle':sample.alignment==='right'?'end':'start'"
                 :clip-path="study.mode==='compare'?'url(#'+(i?'right':'left')+'-pane)':undefined"
                 @click="active=i===1?1:0">
                <text v-for="(line,index) in panels[i].lines" :key="index"
                      :x="panels[i].x" :y="sample.y+index*sample.size*sample.leading" style="white-space:pre">{{ line }}</text>
              </g>
            </template>
          </svg>
        </div>

        <div v-if="issues.length" role="status" class="notice issues">
          <p v-for="message in issues" :key="message">{{ message }}</p>
        </div>

        <div class="try-heading">
          <h2>Try another {{ study.mode==='compare' ? 'font' : layerNames[active].toLowerCase() }}</h2>
          <button type="button" @click="openChooser">Browse all fonts <ArrowUpRight :size="15" /></button>
        </div>
        <div class="suggestions">
          <WorkbenchSuggestion v-for="candidate in suggestions" :key="candidate.id" :family="candidate"
            :current="candidate.id===current.id" :text="layer.text.split('\n')[0]" @click="chooseFamily(candidate.id)" />
        </div>
        <div class="context-actions">
          <button class="link" type="button" @click="$emit('open-family',current.id)">Inspect {{ current.name }}</button>
          <label v-if="current.releases.length>1">
            Release
            <select :value="current.release_id" :disabled="busy" @change="chooseFamily(current.id, Number(($event.target as HTMLSelectElement).value))">
              <option v-for="release in current.releases" :key="release.id" :value="release.id">
                {{ release.version || 'Release #'+release.id }} · {{ dateLabel(release.created) }}{{ release.active?' · Active':'' }}
              </option>
            </select>
          </label>
        </div>
      </section>

      <aside class="panel inspector">
        <div class="row">
          <h2>Typography</h2><span class="spacer" />
          <button class="icon-btn" type="button" aria-label="Reset this layout" title="Reset this layout" @click="changeMode(study.mode,true)"><RotateCcw :size="16" /></button>
        </div>
        <div class="layers">
          <button v-for="i in IDS" :key="i" type="button" :aria-pressed="active===i" @click="active=i">{{ layerNames[i] }}</button>
        </div>
        <label v-if="study.mode==='compare'" class="row sync">
          <input v-model="study.sync" type="checkbox">Sync text and appearance
        </label>
        <label class="studio-field">Text
          <textarea v-model="layer.text" maxlength="1500" dir="auto" :rows="study.mode==='title' && !layer.text.includes('\n')?1:3" />
        </label>
        <div class="studio-field">Font family
          <button type="button" class="font-choice" :disabled="busy" @click="openChooser"><span class="truncate">{{ current.name }}</span><ChevronDown :size="15" /></button>
        </div>
        <label class="studio-field">Style
          <select :value="face.id" @change="changeStyle(Number(($event.target as HTMLSelectElement).value))">
            <option v-for="item in current.faces" :key="item.id" :value="item.id">{{ faceLabel(item,current.faces) }}</option>
          </select>
        </label>
        <label class="slider">
          <span>Size <output>{{ layer.size }} px</output></span>
          <input v-model.number="layer.size" type="range" min="8" max="190">
        </label>
        <label class="slider">
          <span>Letter spacing <output>{{ layer.tracking }} px</output></span>
          <input v-model.number="layer.tracking" type="range" min="-8" max="32" step=".25">
        </label>
        <div class="palette">
          <label>Text color <span>{{ layer.color.toUpperCase() }}</span><input v-model="layer.color" type="color" aria-label="Custom text color"></label>
          <div>
            <button v-for="color in swatches" :key="color" type="button" :style="{backgroundColor:color}" :aria-label="'Choose '+color" :aria-pressed="layer.color===color" @click="layer.color=color" />
          </div>
        </div>
        <details class="advanced">
          <summary>Layout and effects</summary>
          <label class="studio-field">Alignment
            <select v-model="layer.alignment">
              <option value="left">Left</option><option value="center">Center</option><option value="right">Right</option>
            </select>
          </label>
          <label class="studio-field">Case
            <select v-model="layer.transform">
              <option value="none">As typed</option><option value="uppercase">Uppercase</option><option value="lowercase">Lowercase</option>
            </select>
          </label>
          <label v-for="item in extra" :key="item.key" class="slider">
            <span>{{ item.label }} <output>{{ layer[item.key] }} {{ item.unit }}</output></span>
            <input v-model.number="layer[item.key]" type="range" :min="item.min" :max="item.max" :step="item.step">
          </label>
          <label class="row sync"><input v-model="layer.gradient" type="checkbox">Gradient</label>
          <label v-if="layer.gradient" class="row sync">End color <input v-model="layer.end" type="color"></label>
        </details>
        <details v-if="face.axes.length || face.features.length" class="advanced">
          <summary>Variable axes and OpenType</summary>
          <TypeControls v-model="layer.type" :face="face" />
        </details>
        <button type="button" class="btn copy" @click="copyCss"><CodeXml :size="18" />Copy CSS</button>
      </aside>
    </div>

    <Dialog v-if="modal==='choose'" title="Choose a family" width="590px" @close="modal=null">
      <input v-model="q" class="field" placeholder="Search fonts, designers or tags…" type="search" aria-label="Search families" maxlength="170">
      <p v-if="searching" role="status" class="notice">Searching…</p>
      <p v-else-if="!finder.total" class="notice">No matching families.</p>
      <div v-else class="pick-list">
        <button v-for="result in finder.items" :key="result.id" type="button" :disabled="busy||!result.preview_id" @click="chooseFamily(result.id)">
          <span>{{ result.name }}<small>{{ result.preview_id ? [result.category,result.designer].filter(Boolean).join(' · ') : 'Review permissions in the License tab' }}</small></span>
          <Check v-if="result.id===current?.id" :size="16" />
        </button>
      </div>
      <template #footer>
        <span>{{ finder.total.toLocaleString() }} families</span><span class="spacer" />
        <button type="button" class="icon-btn" :disabled="searching||offset===0" aria-label="Previous results" @click="offset-=12"><ChevronLeft /></button>
        <button type="button" class="icon-btn" :disabled="searching||offset+12>=finder.total" aria-label="Next results" @click="offset+=12"><ChevronRight /></button>
      </template>
    </Dialog>
    <Dialog v-if="modal==='background'" title="Canvas background" @close="modal=null">
      <div class="stack">
        <button type="button" class="btn" :class="{selected:study.art==='snow'}" @click="study.art='snow';modal=null">Snowbound village</button>
        <label class="row">Solid color <input v-model="study.bg" type="color" @input="study.art='solid'">
          <button type="button" class="btn" @click="study.art='solid';modal=null">Use solid color</button>
        </label>
        <label class="form-label">Choose a local image<input type="file" class="field" :disabled="busy" accept="image/png,image/jpeg,image/webp" @change="customBackground"></label>
        <p class="muted">Images stay in this tab until you save a preset. Saving includes a resized copy on your Fontarium server.</p>
        <button v-if="study.custom" type="button" class="btn" @click="study.art='custom';modal=null">Reuse selected image</button>
      </div>
    </Dialog>
    <Dialog v-if="modal==='export'" title="Export canvas" @close="modal=null">
      <p v-if="exportProblem" class="notice alert">{{ exportProblem }}</p>
      <div v-else class="stack">
        <p>PNG includes the background and rendered text. Check the result in your target browser, especially for color fonts.</p>
        <button type="button" class="btn primary" :disabled="busy" @click="exportImage('png')">Download PNG · 1920 × 1080</button>
        <p>SVG keeps the text editable and includes the background. Recipients need the exact fonts installed. No font files are embedded.</p>
        <button type="button" class="btn" :disabled="busy" @click="exportImage('svg')">Download live-text SVG</button>
        <p class="muted">Only share designs when your font and image licenses allow it.</p>
      </div>
    </Dialog>
    <Dialog v-if="modal==='save'" title="Save preset" @close="modal=null">
      <form class="stack" @submit.prevent="savePreset(!!selectedPreset)">
        <label class="form-label">Preset name<input v-model="presetName" class="field" type="text" required maxlength="100"></label>
        <p class="muted">Saves this layout, its exact font releases, text, settings and background.</p>
        <div class="row wrap">
          <button type="submit" class="btn primary" :disabled="busy||!presetName.trim()">{{ selectedPreset?'Update preset':'Save preset' }}</button>
          <button v-if="selectedPreset" type="button" class="btn" :disabled="busy||!presetName.trim()" @click="savePreset(false)">Save as new</button>
        </div>
      </form>
    </Dialog>
    <Dialog v-if="modal==='presets'" title="Saved presets" @close="modal=null">
      <p v-if="!presets.length" class="muted">Save a layout to return to it later.</p>
      <div v-for="item in presets" :key="item.id" class="row preset-item">
        <button type="button" class="pick-preset" :disabled="busy" @click="loadPreset(item)">{{ item.name }}</button>
        <button type="button" class="icon-btn danger" :aria-label="'Delete '+item.name" :disabled="busy" @click="toDelete=item;modal='delete'"><Trash2 /></button>
      </div>
    </Dialog>
    <Dialog v-if="modal==='delete'" title="Delete preset?" @close="modal=null">
      <p>Delete “{{ toDelete?.name }}” and its saved settings? Your fonts will be preserved.</p>
      <template #footer>
        <button type="button" class="btn" @click="modal='presets'">Cancel</button>
        <button type="button" class="btn danger" :disabled="busy" @click="deletePreset">Delete preset</button>
      </template>
    </Dialog>
  </div>
</template>

<style scoped>
.studio{min-width:0}
.studio-heading,.preset-label,.studio-actions,.canvas-top,.try-heading,.try-heading button,.font-choice,.slider span,.palette label,.palette>div,.context-actions,.context-actions label,.background-button{display:flex;align-items:center}
.studio-heading{gap:22px;flex-wrap:wrap;margin-bottom:22px}
.studio-actions{margin-left:auto;gap:12px}
.studio-actions .btn{padding-inline:19px}
.preset-label{gap:9px;color:var(--ui);height:26px;border-left:1px solid var(--edge);padding-left:23px;max-width:min(310px,100%);font-weight:490}
.preset-label:hover,.try-heading button:hover,.background-button:hover{color:var(--hot)}
.editor-grid{display:grid;grid-template-columns:minmax(0,1fr) clamp(274px,27.7%,368px);gap:20px;align-items:start}
.editor-grid section{min-width:0}
.empty-work{display:grid;gap:14px;place-items:center;padding:55px 20px;text-align:center}
.canvas{overflow:hidden;min-width:0}
.canvas-top{gap:11px;padding:10px 15px 10px 22px;min-height:53px;color:var(--muted)}
.canvas-top select{border:0;background:var(--surf);font-weight:540;color:var(--ink);padding:3px 4px 3px 0}
.background-button{gap:8px;padding-right:19px;border-right:1px solid var(--edge);color:var(--ui);font-size:13px;font-weight:470}
.stage{display:block;width:100%;aspect-ratio:16/9;border-radius:10px;overflow:hidden}
.stage [data-layer]{cursor:pointer}
.canvas.enlarged{position:fixed;inset:0;z-index:1000;border-radius:0;display:grid;place-content:center;background:var(--bg)}
.enlarged .stage{width:min(100vw,calc((100dvh - 60px)*1.77777))}
.issues{margin-top:14px;line-height:1.55}
.try-heading{justify-content:space-between;margin:26px 0 14px;gap:8px}
.try-heading h2{font-size:19px;font-weight:600;letter-spacing:-.3px}
.try-heading button{font-size:13px;font-weight:480;gap:4px;color:var(--ui);flex-shrink:0}
.suggestions{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px}
.context-actions,.context-actions label{gap:12px;flex-wrap:wrap;color:var(--muted)}
.context-actions{justify-content:space-between;margin-top:18px;font-size:13px}
.context-actions label{min-width:0;max-width:100%}
.context-actions select{max-width:100%;color:var(--ui);background:var(--surf);border:1px solid var(--edge);border-radius:7px;padding:5px}
.inspector{padding:14px 21px 23px}
.inspector h2{font-size:17px;font-weight:620;letter-spacing:-.3px}
.inspector .icon-btn{margin-right:-7px}
.layers{display:flex;gap:4px;border-radius:8px;background:var(--bg);padding:3px;margin:12px 0 22px}
.layers button{flex:1;padding:8px 0;line-height:1.3;font-size:13.5px;font-weight:520;border-radius:6px;color:var(--muted)}
.layers button[aria-pressed=true]{background:var(--select);color:var(--ink)}
.sync{font-size:13px;margin:16px 0}
.studio-field,.slider{display:block;font-size:13px;font-weight:470;color:var(--muted);margin:19px 0}
.studio-field select,.font-choice,.studio-field textarea{display:block;max-width:100%;min-width:0;width:100%;border:1px solid var(--edge);border-radius:7px;background:var(--bar);color:var(--ink);font-weight:460;font-size:14px;margin-top:8px;min-height:40px;padding:9px 12px;line-height:20px}
.studio-field textarea{resize:vertical}
.font-choice{display:flex;justify-content:space-between;gap:8px}
.slider span,.palette>div{justify-content:space-between}
.slider output,.palette label span{color:var(--ui);font-variant-numeric:tabular-nums}
.slider input{margin-top:8px}
.palette{margin-top:21px;padding:21px 0;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
.palette label{gap:9px;margin-bottom:16px}
.palette label span{margin-left:auto;font-family:ui-monospace,monospace}
.palette label input{width:24px;height:24px;border:0;padding:0}
.palette>div{padding-inline:3px}
.palette>div button{height:25px;width:25px;border:1px solid var(--edge);border-radius:50%}
.palette>div button[aria-pressed=true]{outline:1.5px solid var(--hot);outline-offset:3px}
.advanced{padding:11px 0;border-top:1px solid var(--line);font-size:13px;color:var(--ui)}
.advanced summary{font-weight:510}
.advanced[open] summary{margin-bottom:13px}
.copy{display:flex;width:100%;margin-top:13px;min-height:41px}
.pick-list{margin-top:12px}
.pick-list button,.preset-item{display:flex;align-items:center;justify-content:space-between;width:100%;padding:10px;text-align:left;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.pick-list button:hover,.preset-item:hover{background:var(--soft)}
.pick-list button small{display:block;margin-top:4px}
.pick-preset{flex:1;text-align:left;overflow-wrap:anywhere}
@media(min-width:1201px){.editor-grid section{position:sticky;top:12px}}
@media(max-width:1200px){.suggestions{grid-template-columns:repeat(2,minmax(0,1fr))}.inspector{padding:14px 16px}.editor-grid{gap:14px}.studio-heading{gap:13px}.studio-actions .btn{padding-inline:10px}}
@media(max-width:975px){.editor-grid{grid-template-columns:minmax(0,1fr)}.suggestions{grid-template-columns:repeat(4,minmax(0,1fr))}.inspector{padding:15px 23px}.palette{max-width:300px}}
@media(max-width:640px){.studio-heading{margin-bottom:14px}.studio-actions{width:100%;margin:0}.studio-actions .btn{flex:1}.preset-label{padding-left:10px;max-width:48%}.suggestions{grid-template-columns:repeat(2,minmax(0,1fr))}.canvas-top{padding:8px 9px;min-height:42px;gap:7px}.background-button{gap:0;padding-right:9px}.background-button span,.canvas-top small{display:none}.try-heading{margin:17px 0 11px}.try-heading h2{font-size:16px}.try-heading button{font-size:12px}.inspector{padding:12px 16px}}
</style>
