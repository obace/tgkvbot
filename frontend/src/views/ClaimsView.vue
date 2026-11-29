<template>
  <n-card title="用户领取记录">
    <template #header-extra>
      <n-space>
        <n-button @click="exportClaims">导出 CSV</n-button>
        <n-button type="error" secondary @click="confirmClearClaims">清空记录</n-button>
      </n-space>
    </template>

    <n-space style="margin-bottom: 14px" align="center">
      <n-input
        v-model:value="search"
        placeholder="搜索 TG ID / 用户名 / 昵称 / 激活码"
        clearable
        style="width: 280px"
        @keyup.enter="onFilterChange"
        @clear="onFilterChange"
      />
      <n-button @click="onFilterChange">搜索</n-button>
    </n-space>

    <n-data-table
      remote
      :loading="loading"
      :columns="columns"
      :data="claims"
      :pagination="pagination"
      @update:page="onPageChange"
      @update:page-size="onPageSizeChange"
    />
  </n-card>
</template>

<script setup>
import { h, onMounted, reactive, ref } from 'vue'
import { NButton, NCheckbox, NSpace, NTag, useDialog, useMessage } from 'naive-ui'
import { apiFetch, getToken } from '../api'

const message = useMessage()
const dialog = useDialog()

const claims = ref([])
const loading = ref(false)
const search = ref('')

const pagination = reactive({
  page: 1,
  pageSize: 20,
  itemCount: 0,
  showSizePicker: true,
  pageSizes: [20, 50, 100],
})

const revokeRecord = (row) => {
  const restore = ref(false)
  dialog.warning({
    title: '撤销领取记录',
    content: () =>
      h('div', [
        h('p', `确定撤销用户 ${row.tg_fullname || row.tg_user_id} 的该条领取记录吗？撤销后该用户可再次领取。`),
        h(
          NCheckbox,
          { checked: restore.value, 'onUpdate:checked': (v) => (restore.value = v) },
          () => '同时将该激活码退回待领取库存',
        ),
      ]),
    positiveText: '确认撤销',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await apiFetch(`/api/claims/${row.id}?restore_code=${restore.value}`, { method: 'DELETE' })
        message.success(res.restored ? '已撤销记录并退回激活码' : '已撤销领取记录')
        await loadClaims()
      } catch (err) {
        message.error(err.message)
      }
    },
  })
}

const banUser = (row) => {
  dialog.error({
    title: '加入黑名单',
    content: `确定将 TG 用户 ${row.tg_user_id} (${row.tg_fullname || '无昵称'}) 加入黑名单吗？`,
    positiveText: '确认封禁',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await apiFetch('/api/blacklist', {
          method: 'POST',
          body: { tg_user_id: row.tg_user_id, reason: '后台手动封禁' },
        })
        message.success('已加入黑名单')
        await loadClaims()
      } catch (err) {
        message.error(err.message)
      }
    },
  })
}

const columns = [
  { title: 'TG 用户 ID', key: 'tg_user_id', width: 130, render: (r) => h('code', r.tg_user_id) },
  { title: '用户名', key: 'tg_username', width: 130, render: (r) => (r.tg_username ? `@${r.tg_username}` : '—') },
  { title: '昵称', key: 'tg_fullname', width: 140 },
  { title: '激活码', key: 'code', render: (r) => h('code', r.code) },
  { title: '领取时间', key: 'claimed_at', width: 170 },
  {
    title: '操作',
    key: 'actions',
    width: 165,
    render: (r) =>
      h(NSpace, { size: 'small' }, () => [
        h(NButton, { size: 'tiny', type: 'warning', onClick: () => revokeRecord(r) }, () => '撤销'),
        r.is_blacklisted
          ? h(NTag, { size: 'small', type: 'error' }, () => '已封禁')
          : h(NButton, { size: 'tiny', type: 'error', onClick: () => banUser(r) }, () => '拉黑'),
      ]),
  },
]

const loadClaims = async () => {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(pagination.page),
      page_size: String(pagination.pageSize),
      search: search.value,
    })
    const res = await apiFetch(`/api/claims?${params.toString()}`)
    claims.value = res.items
    pagination.itemCount = res.total
  } catch (err) {
    message.error(err.message)
  } finally {
    loading.value = false
  }
}

const onFilterChange = () => {
  pagination.page = 1
  loadClaims()
}

const onPageChange = (p) => {
  pagination.page = p
  loadClaims()
}

const onPageSizeChange = (ps) => {
  pagination.pageSize = ps
  pagination.page = 1
  loadClaims()
}

const exportClaims = () => {
  const params = new URLSearchParams({ token: getToken() })
  window.open(`/api/claims/export?${params.toString()}`, '_blank')
}

const confirmClearClaims = () => {
  dialog.error({
    title: '高危操作确认',
    content: '确定清空所有领取记录吗？清空后对应用户将可以重新领取，但不会恢复已发出的激活码。',
    positiveText: '确认清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await apiFetch('/api/claims/clear', {
          method: 'POST',
          body: { group_id: null },
        })
        message.success(`已清空 ${res.deleted} 条记录`)
        await loadClaims()
      } catch (err) {
        message.error(err.message)
      }
    },
  })
}

onMounted(loadClaims)
</script>
