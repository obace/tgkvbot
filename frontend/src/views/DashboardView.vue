<template>
  <n-space vertical :size="18">
    <n-grid :cols="4" :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <n-gi span="4 m:2 l:1">
        <n-card>
          <div style="display: flex; align-items: center; justify-content: space-between">
            <div>
              <div style="font-size: 13px; opacity: 0.65; margin-bottom: 6px">激活码总量</div>
              <div style="font-size: 28px; font-weight: 700; line-height: 1.1">{{ data.stats.total }}</div>
            </div>
            <div style="width: 44px; height: 44px; border-radius: 12px; background: rgba(79, 70, 229, 0.12); color: #4f46e5; display: flex; align-items: center; justify-content: center">
              <Layers :size="22" />
            </div>
          </div>
        </n-card>
      </n-gi>

      <n-gi span="4 m:2 l:1">
        <n-card>
          <div style="display: flex; align-items: center; justify-content: space-between">
            <div>
              <div style="font-size: 13px; opacity: 0.65; margin-bottom: 6px">当前可用库存</div>
              <div style="display: flex; align-items: center; gap: 8px">
                <span style="font-size: 28px; font-weight: 700; line-height: 1.1">{{ data.stats.available }}</span>
                <n-tag
                  v-if="data.stats.low_stock_threshold > 0 && data.stats.available <= data.stats.low_stock_threshold"
                  type="warning"
                  size="small"
                >
                  低库存
                </n-tag>
              </div>
            </div>
            <div style="width: 44px; height: 44px; border-radius: 12px; background: rgba(16, 185, 129, 0.12); color: #10b981; display: flex; align-items: center; justify-content: center">
              <PackageCheck :size="22" />
            </div>
          </div>
        </n-card>
      </n-gi>

      <n-gi span="4 m:2 l:1">
        <n-card>
          <div style="display: flex; align-items: center; justify-content: space-between">
            <div>
              <div style="font-size: 13px; opacity: 0.65; margin-bottom: 6px">累计已领取</div>
              <div style="display: flex; align-items: baseline; gap: 8px">
                <span style="font-size: 28px; font-weight: 700; line-height: 1.1">{{ data.stats.claimed }}</span>
                <span style="font-size: 12px; color: #0ea5e9; font-weight: 500">今日 +{{ data.stats.today_claimed }}</span>
              </div>
            </div>
            <div style="width: 44px; height: 44px; border-radius: 12px; background: rgba(14, 165, 233, 0.12); color: #0ea5e9; display: flex; align-items: center; justify-content: center">
              <Send :size="20" />
            </div>
          </div>
        </n-card>
      </n-gi>

      <n-gi span="4 m:2 l:1">
        <n-card>
          <div style="display: flex; align-items: center; justify-content: space-between">
            <div>
              <div style="font-size: 13px; opacity: 0.65; margin-bottom: 6px">黑名单用户</div>
              <div style="font-size: 28px; font-weight: 700; line-height: 1.1">{{ data.stats.blacklist_count }}</div>
            </div>
            <div style="width: 44px; height: 44px; border-radius: 12px; background: rgba(244, 63, 94, 0.12); color: #f43f5e; display: flex; align-items: center; justify-content: center">
              <ShieldAlert :size="22" />
            </div>
          </div>
        </n-card>
      </n-gi>
    </n-grid>

    <n-card title="Bot 运行状态">
      <template #header-extra>
        <n-space>
          <n-button size="small" @click="loadData" :loading="loading">刷新</n-button>
          <n-button size="small" type="primary" @click="restartBot" :loading="restarting">重启 Bot</n-button>
        </n-space>
      </template>
      <n-space align="center" :size="24" wrap>
        <div style="display: flex; align-items: center; gap: 10px">
          <n-tag :type="statusTagType" size="medium" round>
            <template #icon>
              <span
                v-if="data.bot.status === 'running'"
                class="pulse-dot"
              />
            </template>
            {{ statusLabel }}
          </n-tag>
          <span style="font-weight: 600">{{ data.bot.detail || '暂无详情' }}</span>
        </div>
        <div style="font-size: 13px; opacity: 0.7">
          最近心跳：{{ data.bot.heartbeat_at || '暂无心跳记录' }}
        </div>
        <div style="font-size: 13px; opacity: 0.7">
          通知机器人：
          <n-tag :type="data.bot.has_notify ? 'success' : 'default'" size="small">
            {{ data.bot.has_notify ? '已配置' : '未配置' }}
          </n-tag>
        </div>
      </n-space>
    </n-card>

    <n-card title="最近 Bot 运行日志">
      <n-table :bordered="false" size="small" v-if="data.logs.length">
        <thead>
          <tr>
            <th style="width: 170px">时间</th>
            <th style="width: 80px">级别</th>
            <th>内容</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="log in data.logs" :key="log.id">
            <td style="font-size: 12px; opacity: 0.7; font-family: monospace">{{ log.created_at }}</td>
            <td>
              <n-tag :type="log.level === 'ERROR' ? 'error' : 'info'" size="small">{{ log.level }}</n-tag>
            </td>
            <td style="font-size: 13px">{{ log.message }}</td>
          </tr>
        </tbody>
      </n-table>
      <n-empty v-else description="暂无运行日志" />
    </n-card>
  </n-space>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { Layers, PackageCheck, Send, ShieldAlert } from 'lucide-vue-next'
import { apiFetch } from '../api'

const message = useMessage()
const loading = ref(false)
const restarting = ref(false)
const data = ref({
  stats: { total: 0, available: 0, claimed: 0, today_claimed: 0, blacklist_count: 0, low_stock_threshold: 5 },
  bot: { status: 'stopped', detail: '', heartbeat_at: '', has_service_token: false, has_notify: false },
  logs: [],
})

const statusLabel = computed(() => {
  const map = { running: '运行中', stopped: '已停止', offline: '离线/心跳超时', error: '异常' }
  return map[data.value.bot.status] || data.value.bot.status
})

const statusTagType = computed(() => {
  const map = { running: 'success', stopped: 'default', offline: 'warning', error: 'error' }
  return map[data.value.bot.status] || 'default'
})

const loadData = async () => {
  loading.value = true
  try {
    data.value = await apiFetch('/api/dashboard')
  } catch (err) {
    message.error(err.message)
  } finally {
    loading.value = false
  }
}

const restartBot = async () => {
  restarting.value = true
  try {
    const res = await apiFetch('/api/settings/restart-bot', { method: 'POST' })
    message.success(res.message)
    setTimeout(loadData, 1500)
  } catch (err) {
    message.error(err.message)
  } finally {
    restarting.value = false
  }
}

onMounted(loadData)
</script>

<style scoped>
.pulse-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #10b981;
  box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.7);
  animation: pulse 1.8s infinite;
}

@keyframes pulse {
  0% {
    box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.6);
  }
  70% {
    box-shadow: 0 0 0 6px rgba(16, 185, 129, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(16, 185, 129, 0);
  }
}
</style>
