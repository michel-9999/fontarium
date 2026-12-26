<script setup lang="ts">
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import type { Rule, Library } from './types'
import { fieldList } from './rules'
const props = withDefaults(defineProps<{ library: Library; depth?: number }>(), { depth: 0 })
const r = defineModel<Rule>({ required: true })
const fields = computed(() => fieldList(props.library))
const children = computed(() => ('all' in r.value ? r.value.all : 'any' in r.value ? r.value.any : []))
const mode = computed(() =>
  'all' in r.value ? 'all' : 'any' in r.value ? 'any' : 'not' in r.value ? 'not' : 'predicate',
)
const current = computed(() => {
  const v = r.value
  return fields.value.find((f) => 'field' in v && f[0] === v.field)
})
function switchField(e: Event) {
  const id = (e.target as HTMLSelectElement).value
  const f = fields.value.find((f) => f[0] === id)
  const data = f?.[2]
  r.value = {
    field: id,
    value:
      data === 'number' ? 1 : data === 'boolean' ? true : data === 'select' ? (f?.[3]?.[0]?.[0] ?? '') : '',
  }
}
function switchGroup(e: Event) {
  const match = (e.target as HTMLSelectElement).value
  r.value = match === 'all' ? { all: children.value } : { any: children.value }
}
function setInverse(i: number) {
  const old = children.value[i]
  children.value[i] = 'not' in old ? old.not : { not: old }
}
</script>
<template>
  <div v-if="'field' in r" class="condition row">
    <select class="field" aria-label="Rule field" :value="r.field" @change="switchField">
      <option
        v-for="[key, name, kind, values] in fields"
        :key="key"
        :value="key"
        :disabled="kind === 'select' && !values?.length"
      >
        {{ name }}
      </option>
    </select>
    <select
      v-if="current?.[2] === 'number' || current?.[2] === 'date'"
      :value="r.op || 'eq'"
      class="field op"
      aria-label="Rule operator"
      @change="r.op = ($event.target as HTMLSelectElement).value as 'eq' | 'lte' | 'gte'"
    >
      <option value="eq">=</option>
      <option value="gte">≥</option>
      <option value="lte">≤</option>
    </select>
    <select v-if="current?.[2] === 'boolean'" v-model="r.value" class="field" aria-label="Rule value">
      <option :value="true">Yes</option>
      <option :value="false">No</option>
    </select>
    <select
      v-else-if="current?.[2] === 'select'"
      v-model="r.value"
      class="field"
      required
      aria-label="Rule value"
    >
      <option v-for="[key, name] in current[3]" :key="key" :value="key">{{ name }}</option>
    </select>
    <input
      v-else-if="current?.[2] === 'number'"
      v-model.number="r.value"
      type="number"
      min="1"
      class="field"
      required
      aria-label="Rule value"
    />
    <input
      v-else
      v-model="r.value"
      :type="current?.[2] === 'date' ? 'date' : 'text'"
      class="field"
      placeholder="Enter text"
      required
      aria-label="Rule value"
    />
  </div>
  <RuleBuilder v-else-if="'not' in r" v-model="r.not" :library="library" :depth="depth + 1" />
  <div v-else class="stack group" :class="{ child: depth }">
    <div class="row wrap">
      <select :value="mode" class="field group-mode" aria-label="Match rules" @change="switchGroup">
        <option value="all">Match all (AND)</option>
        <option value="any">Match any (OR)</option>
      </select>
      <button type="button" class="btn small" @click="children.push({ field: 'favorite', value: true })">
        <Plus />Rule
      </button>
      <button
        v-if="depth < 3"
        type="button"
        class="btn small"
        @click="children.push({ any: [{ field: 'favorite', value: true }] })"
      >
        <Plus />Group
      </button>
    </div>
    <div v-for="(_, i) in children" :key="i" class="rule-line">
      <button
        class="btn small"
        type="button"
        :class="{ selected: 'not' in children[i] }"
        :aria-pressed="'not' in children[i]"
        title="Negate rule"
        @click="setInverse(i)"
      >
        NOT
      </button>
      <RuleBuilder v-model="children[i]" :library="library" :depth="depth + 1" />
      <button class="icon-btn" type="button" aria-label="Remove rule" @click="children.splice(i, 1)">
        <Trash2 />
      </button>
    </div>
    <p v-if="!children.length" class="muted">
      Add rules to filter by rating, features, required characters or other properties.
    </p>
  </div>
</template>
<style scoped>
.group {
  gap: 9px;
}
.group-mode {
  width: auto;
  padding: 6px 8px;
}
.condition {
  gap: 6px;
  flex-wrap: wrap;
}
.condition > .field {
  width: auto;
  flex: 1;
  min-width: min(105px, 100%);
  padding: 8px;
}
.condition .op {
  max-width: 60px;
  min-width: 50px;
}
.rule-line {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) 32px;
  align-items: start;
  gap: 7px;
}
.child {
  border-left: 2px solid var(--select);
  padding: 6px 0 6px 12px;
}
@media (max-width: 640px) {
  .rule-line {
    grid-template-columns: 1fr 32px;
    gap: 4px;
    padding-top: 6px;
    border-top: 1px solid var(--line);
  }
  .rule-line > :first-child {
    justify-self: start;
  }
  .rule-line > :nth-child(2) {
    grid-row: 2;
    grid-column: 1/-1;
  }
  .rule-line > :last-child {
    grid-row: 1;
    grid-column: 2;
  }
}
</style>
