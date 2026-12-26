import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import './style.css'
import { report } from './api'
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'library', component: () => import('./Library.vue') },
    { path: '/family/:id(\\d+)', name: 'family', component: () => import('./Family.vue') },
    { path: '/workbench', name: 'workbench', component: () => import('./Workbench.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
const app = createApp(App)
app.config.errorHandler = (error) => {
  console.error(error)
  report(error)
}
app.use(createPinia()).use(router).mount('#app')
