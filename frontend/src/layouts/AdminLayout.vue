<template>
  <n-layout has-sider style="height: 100dvh; overflow: hidden">
    <n-layout-sider
      bordered
      collapse-mode="width"
      :collapsed-width="68"
      :width="232"
      :collapsed="collapsed"
      :native-scrollbar="false"
      show-trigger
      :style="{
        height: '100dvh',
        background: isDark ? '#0f1523' : '#ffffff',
      }"
      @collapse="collapsed = true"
      @expand="collapsed = false"
    >
      <div
        style="
          height: 60px;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 10px;
          padding: 0 14px;
          border-bottom: 1px solid var(--n-border-color);
        "
      >
        <div
          style="
            width: 34px;
            height: 34px;
            border-radius: 10px;
            background: linear-gradient(135deg, #4f46e5, #7c3aed);
            color: #fff;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            box-shadow: 0 4px 12px rgba(79, 70, 229, 0.28);
          "
        >
          <Sparkles :size="18" />
        </div>
        <div v-if="!collapsed" style="display: flex; flex-direction: column; line-height: 1.2; overflow: hidden">
          <span style="font-weight: 700; font-size: 15px; letter-spacing: -0.2px">KeyVault</span>
          <span style="font-size: 11px; opacity: 0.55">激活码分发中心</span>
        </div>
      </div>

      <div style="padding: 8px 6px">
        <n-menu
          :collapsed="collapsed"
          :collapsed-width="56"
          :collapsed-icon-size="20"
          :options="menuOptions"
          :value="activeKey"
          @update:value="handleMenuSelect"
        />
      </div>
    </n-layout-sider>

    <n-layout style="height: 100dvh" :style="{ background: isDark ? '#0b0f19' : '#f4f6fb' }">
      <n-layout-header
        bordered
        style="
          height: 60px;
          padding: 0 24px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          backdrop-filter: blur(8px);
        "
        :style="{ background: isDark ? 'rgba(19, 26, 41, 0.85)' : 'rgba(255, 255, 255, 0.88)' }"
      >
        <div style="display: flex; align-items: center; gap: 10px">
          <span style="font-size: 17px; font-weight: 600">{{ currentTitle }}</span>
        </div>

        <n-space align="center" :size="10">
          <n-button quaternary circle @click="toggleTheme" :title="isDark ? '切换浅色模式' : '切换深色模式'">
            <template #icon>
              <Sun v-if="isDark" :size="18" />
              <Moon v-else :size="18" />
            </template>
          </n-button>
          <n-button quaternary type="error" size="small" @click="logout">
            <template #icon><LogOut :size="16" /></template>
            退出登录
          </n-button>
        </n-space>
      </n-layout-header>

      <n-layout-content
        :native-scrollbar="false"
        style="height: calc(100dvh - 60px)"
        content-style="padding: 24px; max-width: 1280px; margin: 0 auto; width: 100%;"
        :style="{ background: 'transparent' }"
      >
        <router-view />
      </n-layout-content>
    </n-layout>
  </n-layout>
</template>

<script setup>
import { computed, h, inject, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Ban,
  History,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Moon,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
} from 'lucide-vue-next'
import { clearToken } from '../api'

const route = useRoute()
const router = useRouter()
const collapsed = ref(false)
const isDark = inject('isDark')
const toggleTheme = inject('toggleTheme')

const renderIcon = (IconComp) => () => h(IconComp, { size: 18 })

const menuOptions = [
  { label: '概览看板', key: 'dashboard', icon: renderIcon(LayoutDashboard) },
  { label: '激活码管理', key: 'codes', icon: renderIcon(KeyRound) },
  { label: '领取记录', key: 'claims', icon: renderIcon(History) },
  { label: '黑名单管理', key: 'blacklist', icon: renderIcon(Ban) },
  { label: '机器人与告警', key: 'settings', icon: renderIcon(Settings) },
  { label: '系统安全', key: 'security', icon: renderIcon(ShieldCheck) },
]

const titleMap = {
  dashboard: '概览看板',
  codes: '激活码管理',
  claims: '用户领取记录',
  blacklist: '黑名单管理',
  settings: '机器人与告警设置',
  security: '系统安全',
}

const activeKey = computed(() => route.name || 'dashboard')
const currentTitle = computed(() => titleMap[activeKey.value] || 'KeyVault')

const handleMenuSelect = (key) => {
  router.push({ name: key })
}

const logout = () => {
  clearToken()
  router.push({ name: 'login' })
}
</script>
