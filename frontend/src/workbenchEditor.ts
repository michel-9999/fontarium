import { computed, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { api, notify, report } from './api'
import { fontStyle, initialType, toClipboard, unsupported, useFace } from './studio'
import type { Family, Preset, SearchResult, Summary } from './types'
import { exportStudy, readBackground } from './workbenchExport'
import {
  IDS, assignFace, copySettings, displayedText, linesFor, mediaUrl,
  modeNames, portableCss, readStudy, setup, type Index, type Mode, type Study,
} from './workbenchModel'

const defaultName = { title: 'Alpine title', pair: 'First snowfall', compare: 'Side by side' }

function familyDetails(id:number, release?:number) {
  return api<Family>('/fonts/'+id+(release?'?release_id='+release:''))
}

export function useEditor(initialFamily?:number, initialFace?:number) {
  const study = ref<Study>(setup())
  const active = ref<Index>(0)
  const families = shallowRef<[Family?,Family?]>([])
  const starting = ref(true)
  const busy = ref(false)
  const error = ref('')
  const modal = ref<'choose'|'save'|'export'|'background'|'presets'|'delete'|null>(null)
  const mainSvg = ref<SVGSVGElement>()
  const enlarged = ref(false)
  const recent = shallowRef<Summary[]>([])
  const finder = shallowRef<SearchResult>({items:[],total:0})
  const q = ref('')
  const offset = ref(0)
  const searching = ref(false)
  const presets = shallowRef<Preset[]>([])
  const selectedPreset = ref(0)
  const presetName = ref('')
  const toDelete = ref<Preset>()
  const label = computed(()=> presets.value.find(v=>v.id===selectedPreset.value)?.name || defaultName[study.value.mode])
  const layer = computed(()=>study.value.layers[active.value])
  const layerNames = computed(()=>modeNames[study.value.mode])
  const background = computed(()=>study.value.art==='custom'?study.value.custom:study.value.art==='snow'?mediaUrl:'')
  const sync = computed(()=>study.value.mode==='compare' && study.value.sync)
  const current = computed(()=>families.value[active.value])
  const face = computed(()=>current.value?.faces.find(f=>f.id===layer.value.face))
  const modeCache = new Map<Mode,Study>()
  function elements(i:Index) {
    const source = computed(()=>study.value.layers[i])
    const detail = computed(()=>families.value[i]?.faces.find(f=>f.id===source.value.face))
    const {name, problem} = useFace(()=>detail.value)
    const value = computed(()=>displayedText(source.value))
    const missing = computed(()=>unsupported(detail.value,value.value))
    const applied = computed(()=>{
      const f=detail.value, l=source.value
      return f && name.value ? {
        ...fontStyle(name.value, f, l.type),
        fontSize:l.size+'px',letterSpacing:l.tracking+'px',wordSpacing:l.spacing+'px',
      } : {}
    })
    const width = computed(()=>study.value.mode==='compare'?347:713)
    const start = computed(()=>study.value.mode==='compare'?i*405+29:48.5)
    const x = computed(()=>{
      const l=source.value
      return start.value+(l.alignment==='center'?width.value/2+l.tracking/2:l.alignment==='right'?width.value:0)
    })
    const lines = ref<string[]>([])
    const fits = ref(true)
    watch([value, applied, width, mainSvg, () => source.value.y, () => source.value.leading], () => {
      const probe = mainSvg.value?.querySelector<SVGTextElement>('[data-measure="'+i+'"]')
      if (!probe || !name.value) { lines.value=[]; return }
      const l=source.value
      const split=linesFor(value.value,width.value,word=>{
        probe.textContent = word
        return probe.getComputedTextLength()
      })
      probe.textContent=''
      const last = l.y + (split.length-1) * l.size * l.leading
      fits.value = !l.text.trim() || (last + l.size*0.23 < 456 && l.y >= l.size*0.72)
      lines.value = split
    }, {flush:'post', immediate:true})
    return reactive({ name, problem, applied, lines, x, fits, missing })
  }
  const panels = [elements(0),elements(1)]
  const issues = computed(()=>{
    const messages:string[]=[]
    for (const i of IDS) {
      const panel = panels[i]
      if (!study.value.layers[i].text.trim()) continue
      const prefix = layerNames.value[i]+' · '
      if (panel.problem) messages.push(prefix+panel.problem)
      else if (!panel.name) messages.push(prefix+'Loading font…')
      else if (panel.missing) messages.push(prefix+'Missing '+panel.missing+'. The browser may show fallback characters.')
      else if (!panel.fits) messages.push(prefix+'Text may be clipped. Reduce size or adjust the baseline.')
    }
    return messages
  })
  const exportProblem = computed(()=>{
    if (issues.value.length) return 'Resolve the preview warnings before exporting.'
    if (!study.value.layers.some(l=>l.text.trim())) return 'Add text before exporting.'
    if (study.value.layers.some((l,i)=>l.text.trim()&&!families.value[i]?.permissions.export)) return 'Review the export rights for each family in its License tab.'
    return ''
  })
  const suggestions = computed(()=>{
    const selected = current.value
    if (!selected) return []
    const order:Summary[]=[selected]
    for(const f of recent.value) if(f.preview_id && !order.some(item=>item.id===f.id)) order.push(f)
    return order.slice(0,4)
  })

  watch([active, sync, () => JSON.stringify({ ...layer.value, id:0, release:0, face:0, type:0 })],()=>{
    if (sync.value) copySettings(layer.value,study.value.layers[active.value===0?1:0])
  })

  function select(index:Index, family:Family, faceId?:number, data=study.value) {
    const chosen = family.faces.find(item=>item.id===faceId) || family.faces.find(f=>f.id===family.preview_id) || family.faces[0]
    if (!chosen) throw new Error('No usable face is present in '+family.name)
    assignFace(data.layers[index],family,chosen)
    const next:[Family?,Family?]=[...families.value]
    next[index]=family
    families.value=next
  }
  async function bootstrap() {
    starting.value=true; error.value=''
    try {
      const search = (q='',limit=16)=>api<SearchResult>('/fonts/search','POST',{q,limit})
      const [popular, title, caption, chosen] = await Promise.all([
        search('',24),search('Bebas Neue',5),search('Inter',8),
        initialFamily?familyDetails(initialFamily):Promise.resolve(undefined),
      ])
      const first=title.items.find(f=>f.name==='Bebas Neue'&&f.preview_id)
      const second=caption.items.find(f=>f.name==='Inter'&&f.preview_id)
      recent.value=[...first?[first]:[],...popular.items,...second?[second]:[]]
      const a=chosen || first || recent.value.find(f=>f.preview_id) || popular.items[0]
      if(!a)return
      const b=second || recent.value.find(f=>f.preview_id&&f.id!==a.id) || a
      const fa=chosen || await familyDetails(a.id)
      select(0,fa,initialFace)
      select(1,b.id===fa.id?fa:await familyDetails(b.id))
      // Keep the title on one line for wide display faces.
      if(fa.name!=='Bebas Neue')study.value.layers[0].size=80
    } catch (e) { error.value=e instanceof Error?e.message:'Could not open the workbench.' }
    finally {starting.value=false}
  }
  onMounted(bootstrap)
  function changeMode(mode:Mode, reset=false) {
    if (!reset) modeCache.set(study.value.mode,study.value)
    const data= (!reset && modeCache.get(mode)) || setup(mode)
    for (const i of IDS) {
      const old=study.value.layers[i]
      Object.assign(data.layers[i],{id:old.id,release:old.release,face:old.face,type:reset?initialType(families.value[i]?.faces.find(f=>f.id===old.face)):old.type})
    }
    study.value=data
    active.value=0
    selectedPreset.value=0
  }
  function changeStyle(faceId:number) {
    if (current.value) select(active.value,current.value,faceId)
  }
  async function chooseFamily(id:number, release?:number) {
    if (busy.value) return
    const index=active.value
    busy.value=true
    try {
      const f=await familyDetails(id,release)
      select(index,f)
      recent.value=[f,...recent.value.filter(v=>v.id!==id)].slice(0,36)
      modal.value=null
    } catch (e) { report(e) }
    finally { busy.value=false }
  }
  watch(q,()=>offset.value=0)
  watch([modal, q, offset],([value,query,skip],_,cleanup)=>{
    if (value !== 'choose') return
    searching.value=true
    const controller=new AbortController()
    const timer=setTimeout(async()=>{
      try {
        finder.value=await api<SearchResult>('/fonts/search','POST',{q:query,limit:12,offset:skip},controller.signal)
      } catch (e) { if (!controller.signal.aborted) report(e) }
      finally {if(!controller.signal.aborted)searching.value=false}
    },170)
    cleanup(()=>{clearTimeout(timer);controller.abort()})
  })
  async function customBackground(event:Event) {
    const input=event.target as HTMLInputElement
    const file=input.files?.[0]
    if (!file) return
    busy.value=true
    try {
      study.value.custom=await readBackground(file)
      study.value.art='custom'
      modal.value=null
    } catch(e) { report(e) }
    finally {input.value='';busy.value=false}
  }
  async function copyCss() {
    if (!face.value || !current.value) return
    try {await toClipboard(portableCss(current.value,face.value,layer.value));notify('CSS copied. Supply the licensed font in your own project.')}
    catch(e){report(e)}
  }
  async function exportImage(kind:'svg'|'png') {
    if (!mainSvg.value || exportProblem.value || busy.value) return
    busy.value=true
    try {
      await document.fonts.ready
      await exportStudy(mainSvg.value,readStudy(study.value),kind,label.value)
      modal.value=null
    } catch(e){report(e)}
    finally {busy.value=false}
  }

  async function openPresets() {
    busy.value=true
    try {
      presets.value=await api<Preset[]>('/presets')
      modal.value='presets'
    } catch(e){report(e)}
    finally {busy.value=false}
  }
  async function loadPreset(preset:Preset) {
    busy.value=true
    try {
      const data=readStudy(preset.data)
      const [a,b]=await Promise.all(data.layers.map(layer=>familyDetails(layer.id,layer.release)))
      if(!a.faces.some(f=>f.id===data.layers[0].face)||!b.faces.some(f=>f.id===data.layers[1].face))throw new Error('A face in this preset is missing.')
      families.value=[a,b]
      study.value=data
      modeCache.clear()
      selectedPreset.value=preset.id
      active.value=0
      modal.value=null
    } catch(e) {report(e)}
    finally {busy.value=false}
  }
  async function savePreset(replace:boolean) {
    if (!presetName.value.trim()||busy.value) return
    busy.value=true
    try {
      const data=readStudy(study.value)
      if (data.art!=='custom') data.custom=''
      const item=await api<Preset>(replace?'/presets/'+selectedPreset.value:'/presets',replace?'PATCH':'POST',{name:presetName.value.trim(),data})
      presets.value=[item,...presets.value.filter(p=>p.id!==item.id)]
      selectedPreset.value=item.id
      modal.value=null
      notify('Preset saved')
    } catch(e){report(e)}
    finally{busy.value=false}
  }
  async function deletePreset() {
    if (!toDelete.value || busy.value) return
    busy.value=true
    try{
      const id=toDelete.value.id
      await api('/presets/'+id,'DELETE')
      presets.value=presets.value.filter(v=>v.id!==id)
      if(selectedPreset.value===id)selectedPreset.value=0
      modal.value='presets'
      notify('Preset deleted')
    }catch(e){report(e)}
    finally{busy.value=false}
  }
  return {study,active,starting,busy,error,modal,mainSvg,enlarged,finder,q,offset,searching,presets,
    selectedPreset,presetName,toDelete,label,layer,layerNames,background,current,face,panels,issues,
    exportProblem,suggestions,bootstrap,changeMode,changeStyle,chooseFamily,customBackground,copyCss,exportImage,
    openPresets,loadPreset,savePreset,deletePreset}
}
