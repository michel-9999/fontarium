export type Rule = { all: Rule[] } | { any: Rule[] } | { not: Rule } | Predicate
export type Predicate = { field: string; value: string | number | boolean; op?: 'eq' | 'gte' | 'lte' }
export interface Entity {
  id: number
  name: string
}
export interface Tag extends Entity {
  color: string
  description: string
  count: number
}
export interface Collection extends Entity {
  color: string
  parent_id: number | null
  count: number
  position?: number
}
export interface Smart extends Entity {
  rules: Rule
}
export interface Library {
  tags: Tag[]
  collections: Collection[]
  smart: Smart[]
  counts: { all: number; local: number; google: number; favorites: number; recent: number; archived: number }
  categories: string[]
  scripts: string[]
  features: string[]
  last_sync: string | null
  rankings: boolean
}
export interface Axis {
  tag: string
  name: string
  min: number
  max: number
  default: number
}
export interface Instance {
  name: string
  coordinates: Record<string, number>
}
export interface Face {
  id: number
  style: string
  weight: number
  width: number
  italic: boolean
  color: boolean
  format: string
  axes: Axis[]
  features: string[]
  scripts: string[]
  preview: string | null
}
export interface DetailedFace extends Face {
  instances: Instance[]
  coverage: number[][]
  metadata: Record<string, unknown>
  fsType: number
  index: number
  file_id: number
}
export interface Summary extends Entity {
  source: 'local' | 'google'
  designer: string
  foundry: string
  category: string
  license: string
  variable: boolean
  styles: number
  favorite: boolean
  archived: boolean
  rating: number | null
  notes: string
  tags: number[]
  collections: number[]
  added: string
  updated: string
  missing: boolean
  release_id: number
  faces: Face[]
  preview_id: number | null
}
export type SearchResult = { items: Summary[]; total: number }
export interface FileInfo extends Entity {
  size: number
  format: string
  role: string
  hash: string
}
export interface Release {
  id: number
  version: string
  created: string
  active: boolean
  revision: string
}
export interface Permissions {
  preview: boolean
  convert: boolean
  export: boolean
  commercial: boolean
}
export interface Family extends Summary {
  faces: DetailedFace[]
  description: string
  version: string
  metadata: Record<string, unknown>
  original_name: string
  license_text: string
  license_url: string
  permissions: Permissions
  basis?: string
  files: FileInfo[]
  releases: Release[]
}
export interface Preset<T = unknown> extends Entity {
  data: T
}
export type JobState =
  | 'queued'
  | 'running'
  | 'waiting_for_review'
  | 'succeeded'
  | 'partially_succeeded'
  | 'failed'
  | 'cancelled'
export interface Job {
  id: number
  kind: 'sync' | 'import' | 'export' | 'integrity' | 'inbox' | 'backup' | 'cleanup'
  state: JobState
  phase: string
  done: number
  total: number
  errors: string[]
  created: string
  finished: string | null
  details: string[]
  review: { id: number; name: string; candidates: Entity[] }[]
}
export interface Settings {
  sync_enabled: boolean
  sync_hours: number
  inbox_enabled: boolean
  inbox_available: boolean
  api_enabled: boolean
  max_upload_mb: number
  version: string
  usage: Record<'originals' | 'previews' | 'cache' | 'staging' | 'free', number>
  last_sync: string | null
}
export interface Query {
  q: string
  rules: Rule
}
export type Group = 'tags' | 'collections' | 'smart-collections'
export type Theme = 'dark' | 'light' | 'system'
export type Layout = 'grid' | 'list' | 'compact'
export type Sort =
  | 'recent'
  | 'name'
  | 'name_desc'
  | 'rating'
  | 'styles'
  | 'updated'
  | 'popularity'
  | 'trending'
export interface Preferences {
  text: string
  size: number
  style: string
  fg: string
  bg: string
  sort: Sort
  layout: Layout
  theme: Theme
}
