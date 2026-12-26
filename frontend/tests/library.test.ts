import { describe, it, expect } from 'vitest'
import {
  combine,
  emptyRule,
  formatSize,
  makeFilter,
  orderCollections,
  parseRule,
  pickFace,
  scopeState,
} from '../src/rules'
import type { Collection, Face, Library, Summary } from '../src/types'
const folder = (id: number, parent_id: number | null): Collection => ({
  id,
  parent_id,
  name: 'Folder ' + id,
  color: '#fa383a',
  count: 0,
})
const library: Library = {
  tags: [],
  collections: [folder(3, 2), folder(1, null), folder(2, 1)],
  smart: [{ id: 7, name: 'Serif', rules: { field: 'category', value: 'Serif' } }],
  counts: { all: 0, local: 0, google: 0, favorites: 0, recent: 0, archived: 0 },
  categories: [],
  scripts: [],
  features: [],
  last_sync: null,
  rankings: false,
}
const face: Face = {
  id: 1,
  style: 'Regular',
  weight: 400,
  width: 5,
  italic: false,
  color: false,
  format: 'TTF',
  preview: '/api/v1/faces/1/preview',
  axes: [],
  features: [],
  scripts: [],
}
const italic = { ...face, id: 2, italic: true, style: 'Italic' }
const variable = { ...face, id: 3, axes: [{ tag: 'wght', name: 'Weight', min: 100, max: 900, default: 400 }] }
const summary = { faces: [face, italic, variable], preview_id: 1 } as Summary
describe('catalog and saved views', () => {
  it('traverses a nested collection tree in parent order', () => {
    expect(orderCollections(library.collections).map((x) => [x.item.id, x.depth])).toEqual([
      [1, 0],
      [2, 1],
      [3, 2],
    ])
  })
  it('uses custom order and keeps children with their parents', () => {
    const rows = [...library.collections, folder(4, null)]
    rows[1] = { ...rows[1], position: 99 }
    expect(orderCollections(rows).map((x) => x.item.id)).toEqual([4, 1, 2, 3])
  })
  it('restricts the archive to archived families', () => {
    expect(makeFilter(library, { scope: 'archived' })).toEqual({ field: 'archived', value: true })
    expect(makeFilter(library, {})).toEqual(emptyRule())
  })
  it('applies saved rules together with selected quick filters', () => {
    expect(makeFilter(library, { scope: 'smart.7', variable: '1' })).toEqual({
      all: [
        { field: 'category', value: 'Serif' },
        { field: 'variable', value: true },
      ],
    })
  })
  it('preserves nested AND, OR and NOT rules', () => {
    const rules = {
      all: [{ not: { field: 'favorite', value: false } }, { any: [{ field: 'rating', value: 5 }] }],
    }
    expect(parseRule(JSON.stringify(rules))).toEqual(rules)
    expect(combine([emptyRule(), rules])).toEqual(rules)
  })
  it('ignores malformed rules and marks deleted groups unavailable', () => {
    expect(parseRule(JSON.stringify({ any: [null] }))).toEqual(emptyRule())
    expect(scopeState(library, 'tag.9').invalid).toBe(true)
  })
  it('selects available styles and flags unavailable combinations', () => {
    expect(pickFace(summary, '400-i').face.id).toBe(2)
    expect(pickFace(summary, '900')).toMatchObject({ weight: 900, fallback: false, face: { id: 3 } })
    expect(pickFace(summary, '700-i')).toMatchObject({ weight: 400, italic: false, fallback: true })
  })
  it('reports binary storage units', () => expect(formatSize(1024 ** 3)).toBe('1 GiB'))
})
