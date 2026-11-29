<template>
  <n-space vertical :size="18">
    <n-card title="机器人 Token 与通知告警设置">
      <n-form label-placement="left" label-width="150" style="max-width: 760px">
        <n-form-item label="功能机器人 Token">
          <n-input
            v-model:value="form.service_bot_token"
            type="password"
            show-password-on="click"
            placeholder="从 @BotFather 获取的 Service Bot Token"
          />
        </n-form-item>

        <n-form-item label="通知机器人 Token">
          <n-input
            v-model:value="form.notify_bot_token"
            type="password"
            show-password-on="click"
            placeholder="可选，用于向管理员推送领码与低库存告警"
          />
        </n-form-item>

        <n-form-item label="通知接收 Chat ID">
          <n-input-group>
            <n-input
              v-model:value="form.notify_chat_id"
              placeholder="接收通知的个人 Chat ID 或群组 ID"
            />
            <n-button type="info" secondary :loading="testingNotify" @click="testNotify">
              发送测试通知
            </n-button>
          </n-input-group>
        </n-form-item>

        <n-form-item label="低库存预警阈值">
          <n-input-number
            v-model:value="form.low_stock_threshold"
            :min="0"
            :max="10000"
            style="width: 220px"
          />
          <span style="margin-left: 12px; font-size: 12px; opacity: 0.65">
            分组剩余激活码 ≤ 该值时触发预警（0 表示关闭预警）
          </span>
        </n-form-item>

        <n-form-item label="强制要求 @username">
          <n-switch v-model:value="form.require_username" />
          <span style="margin-left: 12px; font-size: 12px; opacity: 0.65">
            开启后，未设置 Telegram 用户名 (@username) 的账号无法领码
          </span>
        </n-form-item>
      </n-form>
    </n-card>

    <n-card title="Cloudflare KV 对接配置（直连 od.obagg.com Worker KV）">
      <n-form label-placement="left" label-width="150" style="max-width: 760px">
        <n-form-item label="Account ID">
          <n-input v-model:value="form.cf_account_id" placeholder="Cloudflare Account ID" />
        </n-form-item>
        <n-form-item label="KV Namespace ID">
          <n-input v-model:value="form.cf_kv_namespace_id" placeholder="Worker 绑定的 _KV Namespace ID" />
        </n-form-item>
        <n-form-item label="API Token">
          <n-input
            v-model:value="form.cf_api_token"
            type="password"
            show-password-on="click"
            placeholder="具备 Workers KV Storage:Edit 权限的 API Token"
          />
        </n-form-item>
      </n-form>
    </n-card>

    <n-card title="Bot 文案与跳转地址配置">
      <n-form label-placement="left" label-width="150" style="max-width: 760px">
        <n-form-item label="注册/跳转网址">
          <n-input v-model:value="form.site_url" placeholder="https://example.com/" />
        </n-form-item>

        <n-tabs type="line" animated style="margin-bottom: 12px">
          <n-tab-pane name="en" tab="English（默认语言）">
            <n-form-item label="Welcome (/start)" style="margin-top: 12px">
              <n-input
                v-model:value="form.welcome_text_en"
                type="textarea"
                :rows="5"
                placeholder="Variables: {name}, {site_url}"
              />
            </n-form-item>
            <n-form-item label="Tutorial">
              <n-input
                v-model:value="form.tutorial_text_en"
                type="textarea"
                :rows="6"
                placeholder="Variables: {site_url}"
              />
            </n-form-item>
            <n-form-item label="Help (/help)">
              <n-input
                v-model:value="form.help_text_en"
                type="textarea"
                :rows="5"
                placeholder="Variables: {site_url}"
              />
            </n-form-item>
          </n-tab-pane>

          <n-tab-pane name="zh" tab="中文">
            <n-form-item label="欢迎语 (/start)" style="margin-top: 12px">
              <n-input
                v-model:value="form.welcome_text"
                type="textarea"
                :rows="5"
                placeholder="支持变量 {name} 和 {site_url}"
              />
            </n-form-item>
            <n-form-item label="使用教程文案">
              <n-input
                v-model:value="form.tutorial_text"
                type="textarea"
                :rows="6"
                placeholder="支持变量 {site_url}"
              />
            </n-form-item>
            <n-form-item label="帮助文案 (/help)">
              <n-input
                v-model:value="form.help_text"
                type="textarea"
                :rows="5"
                placeholder="支持变量 {site_url}"
              />
            </n-form-item>
          </n-tab-pane>
        </n-tabs>

        <n-form-item label=" ">
          <n-space>
            <n-button type="primary" :loading="saving" @click="saveSettings">保存所有配置</n-button>
            <n-button @click="restartBot" :loading="restarting">手动重启 Bot</n-button>
          </n-space>
        </n-form-item>
      </n-form>
    </n-card>
  </n-space>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { apiFetch } from '../api'

const message = useMessage()
const saving = ref(false)
const testingNotify = ref(false)
const restarting = ref(false)

const form = reactive({
  service_bot_token: '',
  notify_bot_token: '',
  notify_chat_id: '',
  low_stock_threshold: 5,
  require_username: true,
  site_url: '',
  welcome_text: '',
  tutorial_text: '',
  help_text: '',
  welcome_text_en: '',
  tutorial_text_en: '',
  help_text_en: '',
  cf_account_id: '',
  cf_kv_namespace_id: '',
  cf_api_token: '',
})

const loadSettings = async () => {
  try {
    const res = await apiFetch('/api/settings')
    Object.assign(form, res)
  } catch (err) {
    message.error(err.message)
  }
}

const saveSettings = async () => {
  saving.value = true
  try {
    const res = await apiFetch('/api/settings', { method: 'PUT', body: { ...form } })
    message.success(res.restart_triggered ? '配置已保存，Bot 正在热重启' : '配置已保存')
  } catch (err) {
    message.error(err.message)
  } finally {
    saving.value = false
  }
}

const testNotify = async () => {
  testingNotify.value = true
  try {
    const res = await apiFetch('/api/settings/test-notify', {
      method: 'POST',
      body: {
        notify_bot_token: form.notify_bot_token,
        notify_chat_id: form.notify_chat_id,
      },
    })
    message.success(res.message)
  } catch (err) {
    message.error(err.message)
  } finally {
    testingNotify.value = false
  }
}

const restartBot = async () => {
  restarting.value = true
  try {
    const res = await apiFetch('/api/settings/restart-bot', { method: 'POST' })
    message.success(res.message)
  } catch (err) {
    message.error(err.message)
  } finally {
    restarting.value = false
  }
}

onMounted(loadSettings)
</script>
