<template>
  <n-config-provider
    :theme="isDark ? darkTheme : null"
    :theme-overrides="isDark ? darkOverrides : lightOverrides"
    :locale="zhCN"
    :date-locale="dateZhCN"
  >
    <n-message-provider>
      <n-dialog-provider>
        <router-view />
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { provide, ref } from 'vue'
import { darkTheme, dateZhCN, zhCN } from 'naive-ui'

const isDark = ref(localStorage.getItem('tgbot_theme') === 'dark')
const toggleTheme = () => {
  isDark.value = !isDark.value
  localStorage.setItem('tgbot_theme', isDark.value ? 'dark' : 'light')
}

provide('isDark', isDark)
provide('toggleTheme', toggleTheme)

const commonOverrides = {
  borderRadius: '8px',
  borderRadiusSmall: '6px',
  fontFamily:
    "-apple-system, BlinkMacSystemFont, 'Inter', 'Segoe UI', Roboto, 'PingFang SC', 'Microsoft YaHei', sans-serif",
}

const lightOverrides = {
  common: {
    ...commonOverrides,
    primaryColor: '#4f46e5',
    primaryColorHover: '#4338ca',
    primaryColorPressed: '#3730a3',
    primaryColorSuppl: '#6366f1',
    bodyColor: '#f4f6fb',
    cardColor: '#ffffff',
  },
  Card: {
    borderRadius: '14px',
    borderColor: '#e5e7eb',
    titleFontWeight: '600',
  },
  Button: {
    borderRadiusMedium: '8px',
    borderRadiusLarge: '10px',
    fontWeight: '500',
  },
  Menu: {
    borderRadius: '8px',
  },
}

const darkOverrides = {
  common: {
    ...commonOverrides,
    primaryColor: '#6366f1',
    primaryColorHover: '#818cf8',
    primaryColorPressed: '#4f46e5',
    primaryColorSuppl: '#818cf8',
    bodyColor: '#0b0f19',
    cardColor: '#131a29',
    modalColor: '#161f30',
    popoverColor: '#161f30',
  },
  Card: {
    borderRadius: '14px',
    borderColor: 'rgba(255, 255, 255, 0.08)',
    titleFontWeight: '600',
  },
  Button: {
    borderRadiusMedium: '8px',
    borderRadiusLarge: '10px',
    fontWeight: '500',
  },
  Menu: {
    borderRadius: '8px',
  },
}
</script>

<style>
*,
*::before,
*::after {
  box-sizing: border-box;
}

html,
body {
  margin: 0;
  padding: 0;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

code {
  font-family: 'SF Mono', SFMono-Regular, Consolas, 'Liberation Mono', Menlo, monospace;
  font-size: 0.85em;
  padding: 2px 7px;
  border-radius: 6px;
  background: rgba(99, 102, 241, 0.12);
  color: #6366f1;
}
</style>
