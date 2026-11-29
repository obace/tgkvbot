<template>
  <div
    style="
      height: 100dvh;
      width: 100%;
      box-sizing: border-box;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
      position: relative;
      overflow: hidden;
    "
    :style="{
      background: isDark
        ? 'radial-gradient(circle at 20% 20%, rgba(99, 102, 241, 0.14), transparent 45%), radial-gradient(circle at 80% 80%, rgba(124, 58, 237, 0.12), transparent 45%), #0b0f19'
        : 'radial-gradient(circle at 20% 20%, rgba(79, 70, 229, 0.08), transparent 45%), radial-gradient(circle at 80% 80%, rgba(124, 58, 237, 0.06), transparent 45%), #f4f6fb',
    }"
  >
    <div style="position: absolute; top: 20px; right: 20px">
      <n-button quaternary circle @click="toggleTheme" :title="isDark ? '切换浅色模式' : '切换深色模式'">
        <template #icon>
          <Sun v-if="isDark" :size="18" />
          <Moon v-else :size="18" />
        </template>
      </n-button>
    </div>

    <n-card
      style="width: 400px; border-radius: 18px; box-shadow: 0 20px 50px rgba(0, 0, 0, 0.08)"
      :bordered="true"
    >
      <div style="text-align: center; margin-bottom: 28px">
        <div
          style="
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 54px;
            height: 54px;
            border-radius: 16px;
            background: linear-gradient(135deg, #4f46e5, #7c3aed);
            color: #ffffff;
            margin-bottom: 14px;
            box-shadow: 0 8px 20px rgba(79, 70, 229, 0.3);
          "
        >
          <Sparkles :size="26" />
        </div>
        <h2 style="margin: 0; font-size: 22px; font-weight: 700; letter-spacing: -0.3px">KeyVault</h2>
        <p style="margin: 6px 0 0; font-size: 13px; opacity: 0.6">Telegram 激活码分发管理中心</p>
      </div>

      <n-form @submit.prevent="handleLogin">
        <n-form-item label="管理员密码" :show-feedback="false" style="margin-bottom: 20px">
          <n-input
            v-model:value="password"
            type="password"
            show-password-on="click"
            placeholder="请输入管理员密码"
            size="large"
            autofocus
          />
        </n-form-item>
        <n-button type="primary" block size="large" attr-type="submit" :loading="loading">
          登录管理后台
        </n-button>
      </n-form>
    </n-card>
  </div>
</template>

<script setup>
import { inject, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { Moon, Sparkles, Sun } from 'lucide-vue-next'
import { apiFetch, setToken } from '../api'

const router = useRouter()
const message = useMessage()
const isDark = inject('isDark')
const toggleTheme = inject('toggleTheme')
const password = ref('')
const loading = ref(false)

const handleLogin = async () => {
  if (!password.value) return
  loading.value = true
  try {
    const res = await apiFetch('/api/auth/login', {
      method: 'POST',
      body: { password: password.value },
    })
    setToken(res.access_token)
    message.success('欢迎回来')
    router.push({ name: 'dashboard' })
  } catch (err) {
    message.error(err.message)
  } finally {
    loading.value = false
  }
}
</script>
