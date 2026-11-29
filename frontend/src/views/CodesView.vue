<template>
  <n-space vertical :size="16">
    <!-- Cloudflare KV 联动栏 -->
    <n-card title="Cloudflare KV 联动">
      <template #header-extra>
        <n-space>
          <n-button size="small" @click="loadCfStatus" :loading="cfLoading">刷新状态</n-button>
          <n-button type="primary" size="small" :disabled="!cfStatus.configured" @click="cfGenModalVisible = true">
            ⚡ 生成激活码并同步
          </n-button>
          <n-button type="error" secondary size="small" :disabled="!cfStatus.configured" @click="confirmClearCfKv">
            清空 CF KV
          </n-button>
        </n-space>
      </template>

      <n-space align="center" :size="16" wrap>
        <n-tag v-if="!cfStatus.configured" type="warning" size="medium">
          未配置 Cloudflare KV（请先前往「机器人与告警」填写 Account ID / Namespace ID / API Token）
        </n-tag>
        <template v-else>
          <n-tag type="success" size="medium">已连接 Cloudflare KV</n-tag>
          <span v-if="cfStatus.error" style="color: #ef4444; font-size: 13px">{{ cfStatus.error }}</span>
          <span v-else style="font-size: 13px">
            远端 KV 当前激活码数量：<b>{{ cfStatus.key_count }}</b> 个
          </span>
        </template>
      </n-space>
    </n-card>

    <n-card title="未领取激活码列表">
      <template #header-extra>
        <n-space>
          <n-button type="primary" @click="importModalVisible = true">批量导入</n-button>
          <n-button @click="exportCodes('txt')">导出 TXT</n-button>
          <n-button @click="exportCodes('csv')">导出 CSV</n-button>
          <n-button type="error" secondary @click="confirmClearCodes">清空未领</n-button>
        </n-space>
      </template>

      <n-space style="margin-bottom: 14px" justify="space-between" align="center">
        <n-space>
          <n-input
            v-model:value="search"
            placeholder="搜索激活码..."
            clearable
            style="width: 260px"
            @keyup.enter="onFilterChange"
            @clear="onFilterChange"
          />
          <n-button @click="onFilterChange">搜索</n-button>
        </n-space>

        <n-button
          v-if="checkedRowKeys.length > 0"
          type="error"
          size="small"
          @click="batchDelete"
        >
          批量删除已选 ({{ checkedRowKeys.length }})
        </n-button>
      </n-space>

      <n-data-table
        remote
        :loading="loading"
        :columns="columns"
        :data="codes"
        :row-key="(row) => row.id"
        v-model:checked-row-keys="checkedRowKeys"
        :pagination="pagination"
        @update:page="onPageChange"
        @update:page-size="onPageSizeChange"
      />
    </n-card>

    <!-- 批量导入弹窗 -->
    <n-modal v-model:show="importModalVisible" preset="card" title="批量导入激活码" style="width: 520px">
      <n-space vertical :size="12">
        <n-input
          v-model:value="importText"
          type="textarea"
          :rows="8"
          placeholder="每行一个激活码，或使用英文逗号分隔"
        />
        <div style="font-size: 12px; opacity: 0.75">
          共检测到 {{ importStats.total }} 条，本次输入去重后 {{ importStats.unique }} 条
        </div>
      </n-space>
      <template #footer>
        <n-space justify="end">
          <n-button @click="importModalVisible = false">取消</n-button>
          <n-button type="primary" :loading="importing" @click="submitImport">确认导入</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- CF KV 生成弹窗 -->
    <n-modal v-model:show="cfGenModalVisible" preset="card" title="生成激活码并写入 Cloudflare KV" style="width: 440px">
      <n-form label-placement="left" label-width="130">
        <n-form-item label="生成数量">
          <n-input-number v-model:value="cfGenCount" :min="1" :max="2000" style="width: 100%" />
        </n-form-item>
        <n-form-item label="同步到本地库存">
          <n-switch v-model:value="cfSyncLocal" />
          <span style="margin-left: 10px; font-size: 12px; opacity: 0.65">生成后自动入库供 Bot 发放</span>
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="cfGenModalVisible = false">取消</n-button>
          <n-button type="primary" :loading="cfGenerating" @click="submitCfGenerate">立即生成</n-button>
        </n-space>
      </template>
    </n-modal>
  </n-space>
</template>

<script setup>
import { computed, h, onMounted, reactive, ref } from 'vue'
import { NButton, NCheckbox, NSpace, useDialog, useMessage } from 'naive-ui'
import { apiFetch, getToken } from '../api'

const message = useMessage()
const dialog = useDialog()

const codes = ref([])
const loading = ref(false)
const search = ref('')
const checkedRowKeys = ref([])

// CF KV state
const cfLoading = ref(false)
const cfStatus = ref({ configured: false, key_count: 0, error: '' })
const cfGenModalVisible = ref(false)
const cfGenCount = ref(40)
const cfSyncLocal = ref(true)
const cfGenerating = ref(false)

const pagination = reactive({
  page: 1,
  pageSize: 20,
  itemCount: 0,
  showSizePicker: true,
  pageSizes: [20, 50, 100],
})

const importModalVisible = ref(false)
const importText = ref('')
const importing = ref(false)

const importStats = computed(() => {
  const items = importText.value.replaceAll(',', '\n').split('\n').map((s) => s.trim()).filter(Boolean)
  return { total: items.length, unique: new Set(items).size }
})

const copyCode = async (code) => {
  try {
    await navigator.clipboard.writeText(code)
    message.success('已复制激活码')
  } catch {
    message.warning('复制失败，请手动复制')
  }
}

const columns = [
  { type: 'selection' },
  {
    title: '激活码',
    key: 'code',
    render: (row) => h('code', { style: 'cursor:pointer', onClick: () => copyCode(row.code) }, row.code),
  },
  { title: '入库时间', key: 'created_at', width: 180 },
  {
    title: '操作',
    key: 'actions',
    width: 140,
    render: (row) =>
      h(NSpace, { size: 'small' }, () => [
        h(NButton, { size: 'tiny', onClick: () => copyCode(row.code) }, () => '复制'),
        h(NButton, { size: 'tiny', type: 'error', onClick: () => deleteSingleCode(row.id) }, () => '删除'),
      ]),
  },
]

const loadCfStatus = async () => {
  cfLoading.value = true
  try {
    cfStatus.value = await apiFetch('/api/cf-kv/status')
  } catch (err) {
    message.error(err.message)
  } finally {
    cfLoading.value = false
  }
}

const submitCfGenerate = async () => {
  cfGenerating.value = true
  try {
    const res = await apiFetch('/api/cf-kv/generate', {
      method: 'POST',
      body: { count: cfGenCount.value, sync_to_local: cfSyncLocal.value },
    })
    message.success(
      cfSyncLocal.value
        ? `已生成 ${res.generated} 个激活码写入 CF KV，并同步 ${res.added_local} 个到本地库存`
        : `已生成 ${res.generated} 个激活码写入 CF KV`,
    )
    cfGenModalVisible.value = false
    await Promise.all([loadCfStatus(), loadCodes()])
  } catch (err) {
    message.error(err.message)
  } finally {
    cfGenerating.value = false
  }
}

const confirmClearCfKv = () => {
  const clearLocal = ref(false)
  dialog.error({
    title: '一键清空 Cloudflare KV',
    content: () =>
      h('div', [
        h('p', '确定删除 Cloudflare KV 中的所有激活码吗？删除后，未使用的旧激活码在注册页将全部失效！'),
        h(
          NCheckbox,
          { checked: clearLocal.value, 'onUpdate:checked': (v) => (clearLocal.value = v) },
          () => '同时清空本地未领取激活码库存',
        ),
      ]),
    positiveText: '确认清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await apiFetch('/api/cf-kv/clear', {
          method: 'POST',
          body: { clear_local: clearLocal.value },
        })
        message.success(
          clearLocal.value
            ? `已清空 CF KV ${res.deleted_cf} 条记录，本地库存 ${res.deleted_local} 条`
            : `已清空 CF KV ${res.deleted_cf} 条记录`,
        )
        await Promise.all([loadCfStatus(), loadCodes()])
      } catch (err) {
        message.error(err.message)
      }
    },
  })
}

const loadCodes = async () => {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(pagination.page),
      page_size: String(pagination.pageSize),
      search: search.value,
    })
    const res = await apiFetch(`/api/codes?${params.toString()}`)
    codes.value = res.items
    pagination.itemCount = res.total
  } catch (err) {
    message.error(err.message)
  } finally {
    loading.value = false
  }
}

const onFilterChange = () => {
  pagination.page = 1
  checkedRowKeys.value = []
  loadCodes()
}

const onPageChange = (p) => {
  pagination.page = p
  loadCodes()
}

const onPageSizeChange = (ps) => {
  pagination.pageSize = ps
  pagination.page = 1
  loadCodes()
}

const submitImport = async () => {
  if (!importText.value.trim()) {
    message.warning('请输入激活码')
    return
  }
  importing.value = true
  try {
    const res = await apiFetch('/api/codes/batch', {
      method: 'POST',
      body: { group_id: 1, raw_text: importText.value },
    })
    message.success(`成功导入 ${res.added} 个激活码，跳过重复 ${res.skipped} 个`)
    importText.value = ''
    importModalVisible.value = false
    await loadCodes()
  } catch (err) {
    message.error(err.message)
  } finally {
    importing.value = false
  }
}

const deleteSingleCode = async (id) => {
  try {
    await apiFetch(`/api/codes/${id}`, { method: 'DELETE' })
    message.success('已删除')
    await loadCodes()
  } catch (err) {
    message.error(err.message)
  }
}

const batchDelete = () => {
  dialog.warning({
    title: '批量删除确认',
    content: `确定删除已选中的 ${checkedRowKeys.value.length} 个激活码吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await apiFetch('/api/codes/batch-delete', {
          method: 'POST',
          body: { ids: checkedRowKeys.value },
        })
        message.success(`已删除 ${res.deleted} 个激活码`)
        checkedRowKeys.value = []
        await loadCodes()
      } catch (err) {
        message.error(err.message)
      }
    },
  })
}

const confirmClearCodes = () => {
  dialog.error({
    title: '高危操作确认',
    content: '确定清空所有未领取激活码吗？此操作不可恢复！',
    positiveText: '确认清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await apiFetch('/api/codes/clear', {
          method: 'POST',
          body: { group_id: null },
        })
        message.success(`已清空 ${res.deleted} 个激活码`)
        await loadCodes()
      } catch (err) {
        message.error(err.message)
      }
    },
  })
}

const exportCodes = (fmt) => {
  const params = new URLSearchParams({ fmt, token: getToken() })
  window.open(`/api/codes/export?${params.toString()}`, '_blank')
}

onMounted(() => {
  loadCfStatus()
  loadCodes()
})
</script>
