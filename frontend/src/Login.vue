<script setup lang="ts">
import { ref } from 'vue'
import Brand from './Brand.vue'
import { api } from './api'
import { ArrowRight, LoaderCircle } from 'lucide-vue-next'
const props = defineProps<{ setup: boolean }>()
const emit = defineEmits<{ signedIn: [string] }>()
const username = ref(''),
  password = ref(''),
  confirm = ref(''),
  token = ref(''),
  error = ref(''),
  busy = ref(false)
async function submit() {
  if (props.setup && confirm.value !== password.value) {
    error.value = 'Passwords do not match.'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const body = {
      username: username.value.trim(),
      password: password.value,
      ...(props.setup ? { token: token.value.trim() } : {}),
    }
    const user = await api<{ username: string }>(props.setup ? '/setup' : '/auth/login', 'POST', body)
    emit('signedIn', user.username)
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Could not sign in.'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="login-page">
    <form class="panel stack" @submit.prevent="submit">
      <Brand />
      <h1>{{ setup ? 'Set up your library' : 'Sign in' }}</h1>
      <div v-if="setup" class="notice">
        In your Unraid terminal, run this command to get your one-time setup token. If you renamed the
        container, replace Fontarium with its name.<code>docker exec Fontarium python -m app.cli token</code>
      </div>
      <label v-if="setup" class="form-label"
        >Setup token<input
          v-model="token"
          autocomplete="off"
          type="password"
          class="field"
          required
          autofocus
      /></label>
      <label class="form-label"
        >Username<input
          v-model="username"
          :autofocus="!setup"
          class="field"
          required
          autocomplete="username"
          maxlength="64"
          autocapitalize="off"
      /></label>
      <label class="form-label"
        >Password<input
          v-model="password"
          :autocomplete="setup ? 'new-password' : 'current-password'"
          type="password"
          class="field"
          :placeholder="setup ? 'At least 12 characters' : ''"
          :minlength="setup ? 12 : 1"
          required
      /></label>
      <label v-if="setup" class="form-label"
        >Confirm password<input
          v-model="confirm"
          type="password"
          class="field"
          required
          autocomplete="new-password"
      /></label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button class="btn primary" :disabled="busy">
        <LoaderCircle v-if="busy" class="busy-icon" />{{ setup ? 'Create owner account' : 'Sign in'
        }}<ArrowRight v-if="!busy" />
      </button>
    </form>
  </div>
</template>
<style scoped>
.login-page {
  height: 100%;
  display: flex;
  overflow: auto;
  padding: 20px;
}
form {
  width: min(440px, 100%);
  margin: auto;
  padding: clamp(22px, 6vw, 36px);
  gap: 17px;
  box-shadow: 0 12px 50px #0001;
}
h1 {
  font-size: 25px;
  margin-top: 12px;
}
code {
  display: block;
  margin-top: 8px;
  color: var(--ink);
  user-select: all;
  word-break: break-word;
}
.btn {
  margin-top: 7px;
  height: 42px;
}
</style>
