<script setup lang="ts">
import { onMounted, ref, useId } from 'vue'
import { X } from 'lucide-vue-next'
defineProps<{ title: string; width?: string }>()
defineEmits<{ close: [] }>()
const el = ref<HTMLDialogElement>()
const heading = useId()
onMounted(() => el.value?.showModal())
</script>

<template>
  <Teleport to="body">
    <dialog
      ref="el"
      class="modal"
      :style="{ width: width || '510px' }"
      :aria-labelledby="heading"
      @cancel.prevent="$emit('close')"
      @click.self="$emit('close')"
    >
      <div class="modal-shell">
        <div class="row modal-title">
          <h2 :id="heading">{{ title }}</h2>
          <button class="icon-btn" type="button" aria-label="Close dialog" @click="$emit('close')">
            <X :size="19" />
          </button>
        </div>
        <div class="modal-core"><slot /></div>
        <div v-if="$slots.footer" class="modal-foot row"><slot name="footer" /></div>
      </div>
    </dialog>
  </Teleport>
</template>
