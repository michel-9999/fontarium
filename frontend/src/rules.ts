import type { Library, Predicate, Rule, Collection, Face, Summary } from './types'

export type FieldOption = [
  string,
  string,
  'text' | 'boolean' | 'number' | 'date' | 'select',
  [string | number, string][]?,
]
export const isOp = (r: Rule): r is Predicate => 'field' in r
export function fieldList(l: Library): FieldOption[] {
  const options = (xs: string[]): [string, string][] => xs.map((v) => [v, v])
  return [
    [
      'source',
      'Source',
      'select',
      [
        ['google', 'Google Fonts'],
        ['local', 'My fonts'],
      ],
    ],
    ['category', 'Category', 'select', options(l.categories)],
    ['tag', 'Tag', 'select', l.tags.map((t) => [t.id, t.name])],
    ['collection', 'Collection', 'select', l.collections.map((c) => [c.id, c.name])],
    ['query', 'Search text', 'text'],
    ['characters', 'Required characters', 'text'],
    ['favorite', 'Favorite', 'boolean'],
    ['archived', 'Archived', 'boolean'],
    ['variable', 'Variable', 'boolean'],
    ['italic', 'Has italics', 'boolean'],
    ['color', 'Color font', 'boolean'],
    ['untagged', 'Untagged', 'boolean'],
    ['recent', 'Added in 30 days', 'boolean'],
    ['format', 'File format', 'select', options(['TTF', 'OTF', 'TTC', 'OTC', 'WOFF', 'WOFF2'])],
    ['rating', 'Star rating', 'number'],
    ['styles', 'Number of styles', 'number'],
    ['weight', 'Weight', 'number'],
    ['width', 'Width (1–9)', 'number'],
    ['script', 'Script', 'select', options(l.scripts)],
    ['feature', 'OpenType feature', 'select', options(l.features)],
    ['license', 'License', 'select', options(['Unknown', 'OFL-1.1', 'Apache-2.0', 'UFL-1.0'])],
    ['commercial', 'Commercial use confirmed', 'boolean'],
    ['added', 'Date added', 'date'],
  ]
}
export const emptyRule = (): Rule => ({ all: [] })
export function combine(rules: Rule[]): Rule {
  const valid = rules.filter((r) => !('all' in r && r.all.length === 0))
  return valid.length === 1 ? valid[0] : { all: valid }
}
export const scopes: Record<string, string> = {
  all: 'All fonts',
  google: 'Google Fonts',
  local: 'My fonts',
  favorites: 'Favorites',
  recent: 'Recently added',
  untagged: 'Untagged',
  archived: 'Archived',
}
export interface Shelf {
  scope?: string
  q?: string
  tag?: string
  category?: string
  variable?: string
  rules?: string
}
export function parseRule(json?: string): Rule {
  if (!json) return emptyRule()
  const valid = (r: unknown, d = 0): r is Rule => {
    if (d > 8 || !r || typeof r !== 'object') return false
    if ('field' in r)
      return (
        typeof r.field === 'string' &&
        'value' in r &&
        ['string', 'number', 'boolean'].includes(typeof r.value)
      )
    if ('not' in r) return valid(r.not, d + 1)
    const group = 'all' in r ? r.all : 'any' in r ? r.any : null
    return Array.isArray(group) && group.length <= 100 && group.every((c) => valid(c, d + 1))
  }
  try {
    const item: unknown = JSON.parse(json)
    if (valid(item)) return item
  } catch {
    /* invalid share URL */
  }
  return emptyRule()
}
export function scopeState(l: Library, scope = 'all'): { name: string; rules: Rule; invalid?: boolean } {
  const [g, id] = scope.split('.')
  if (['tag', 'collection', 'smart'].includes(g)) {
    const row = (g === 'tag' ? l.tags : g === 'collection' ? l.collections : l.smart).find(
      (r) => r.id === Number(id),
    )
    if (!row) return { name: 'Unavailable', rules: emptyRule(), invalid: true }
    return { name: row.name, rules: 'rules' in row ? row.rules : { field: g, value: row.id } }
  }
  const name = Object.hasOwn(scopes, scope) ? scopes[scope] : scopes.all
  if (g === 'google' || g === 'local') return { name, rules: { field: 'source', value: g } }
  if (['favorites', 'untagged', 'recent', 'archived'].includes(g))
    return { name, rules: { field: g === 'favorites' ? 'favorite' : g, value: true } }
  return { name, rules: emptyRule() }
}
export function makeFilter(l: Library, q: Shelf): Rule {
  const rules: Rule[] = [scopeState(l, q.scope).rules]
  if (q.category) rules.push({ field: 'category', value: q.category })
  if (q.tag) rules.push({ field: 'tag', value: Number(q.tag) })
  if (q.variable) rules.push({ field: 'variable', value: true })
  if (q.rules) rules.push(parseRule(q.rules))
  return combine(rules)
}
export function orderCollections(collections: Collection[]) {
  const rows: { item: Collection; depth: number }[] = [],
    seen = new Set<number>()
  const ordered = [...collections].sort(
    (a, b) => (a.position ?? 0) - (b.position ?? 0) || a.name.localeCompare(b.name, undefined, { numeric: true }),
  )
  function visit(parent: number | null, depth: number) {
    for (const c of ordered)
      if (c.parent_id === parent && !seen.has(c.id)) {
        seen.add(c.id)
        rows.push({ item: c, depth })
        visit(c.id, depth + 1)
      }
  }
  visit(null, 0)
  return rows
}
export function pickFace(f: Summary, style: string) {
  const first = f.faces.find((x) => x.id === f.preview_id) || f.faces[0]
  const [weight, slant] = style.split('-')
  const target = Number(weight) || 400,
    italic = slant === 'i'
  function exact(face: Face) {
    const w = face.axes.find((a) => a.tag === 'wght'),
      it = face.axes.find((a) => a.tag === 'ital')
    return (
      (w ? w.min <= target && target <= w.max : face.weight === target) &&
      (it ? it.min <= +italic && +italic <= it.max : face.italic === italic)
    )
  }
  const requested = style ? f.faces.find(exact) : first
  const face: Face | undefined = requested || first
  return {
    face,
    fallback: !requested,
    weight: style && requested ? target : face?.weight,
    italic: style && requested ? italic : face?.italic,
  }
}
export function readableColor(c: string) {
  return /^#[a-fA-F0-9]{6}$/.test(c) ? c : '#d37994'
}
export function formatSize(bytes: number) {
  if (!bytes || bytes < 1) return '0 B'
  const index = Math.min(4, Math.floor(Math.log(bytes) / Math.log(1024)))
  return (
    Number((bytes / 1024 ** index).toFixed(index ? 1 : 0)) + ' ' + ['B', 'KiB', 'MiB', 'GiB', 'TiB'][index]
  )
}
export function date(value: string | null) {
  return value ? new Date(value).toLocaleString() : 'Never'
}
