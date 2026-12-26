<script setup lang="ts">
import { useApp } from './store'
import Preferences from './Preferences.vue'
import Assignment from './Assignment.vue'
import Organizer from './Organizer.vue'
import ImportFonts from './ImportFonts.vue'
import ProjectExport from './ProjectExport.vue'
const app = useApp()
</script>
<template>
  <Preferences v-if="app.modal" />
  <Assignment v-if="app.assign" />
  <Organizer v-if="app.editor" />
  <ImportFonts v-if="app.importOpen" />
  <ProjectExport v-if="app.exportRequest" />
</template>
