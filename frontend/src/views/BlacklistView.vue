<template>
  <n-card title="黑名单管理">
    <template #header-extra>
      <n-button type="primary" @click="modalVisible = true">+ 添加黑名单</n-button>
    </template>

    <n-space style="margin-bottom: 14px">
      <n-input
        v-model:value="search"
        placeholder="搜索 TG 用户 ID 或原因..."
        clearable
        style="width: 260px"
        @keyup.enter="onSearch"
        @clear="onSearch"
      />
      <n-button @click="onSearch">搜索</n-button>
    </n-space>

    <n-data-table
      remote
      :loading="loading"
      :columns="columns"
      :data="items"
      :pagination="pagination"
      @update:page="onPageChange"
      @update:page-size="onPageSizeChange"
    />

    <n-modal v-model:show="modalVisible" preset="card" title="添加黑名单用户" style="width: 420px">
      <n-form label-placement="top">
        <n-form-item label="TG 用户 ID">
          <n-input v-model:value="form.tg_user_id" placeholder="例如：123456789" />
        </n-form-item>
        <n-form-item label="封禁原因（可选）">
          <n-input v-model:value="form.reason" placeholder="例如：恶意刷取" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="modalVisible = false">取消</n-button>
          <n-button type="primary" :loading="submitting" @click="submitAdd">确认添加</n-button>
        </n-space>
      </template>
    </n-modal>
  </n-card>
</template>

<script setup>
import { h, onMounted, reactive, ref } from 'vue'
import { NButton, useMessage } from 'naive-ui'
import { apiFetch } from '../api'

const message = useMessage()
const loading = ref(false)
const items = ref([])
const search = ref('')
const modalVisible = ref(false)
const submitting = ref(false)
const form = reactive({ tg_user_id: '', reason: '' })

const pagination = reactive({
  page: 1,
  pageSize: 20,
  itemCount: 0,
  showSizePicker: true,
  pageSizes: [20, 50, 100],
})

const removeUser = async (uid) => {
  try {
    await apiFetch(`/api/blacklist/${encodeURIComponent(uid)}`, { method: 'DELETE' })
    message.success('已移出黑名单')
    await loadList()
  } catch (err) {
    message.error(err.message)
  }
}

const columns = [
  { title: 'TG 用户 ID', key: 'tg_user_id', width: 160, render: (r) => h('code', r.tg_user_id) },
  { title: '封禁原因', key: 'reason', render: (r) => r.reason || '—' },
  { title: '添加时间', key: 'created_at', width: 180 },
  {
    title: '操作',
    key: 'actions',
    width: 120,
    render: (r) => h(NButton, { size: 'tiny', type: 'success', onClick: () => removeUser(r.tg_user_id) }, () => '移出黑名单'),
  },
]

const loadList = async () => {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(pagination.page),
      page_size: String(pagination.pageSize),
      search: search.value,
    })
    const res = await apiFetch(`/api/blacklist?${params.toString()}`)
    items.value = res.items
    pagination.itemCount = res.total
  } catch (err) {
    message.error(err.message)
  } finally {
    loading.value = false
  }
}

const onSearch = () => {
  pagination.page = 1
  loadList()
}

const onPageChange = (p) => {
  pagination.page = p
  loadList()
}

const onPageSizeChange = (ps) => {
  pagination.pageSize = ps
  pagination.page = 1
  loadList()
}

const submitAdd = async () => {
  if (!form.tg_user_id.trim()) {
    message.warning('请输入 TG 用户 ID')
    return
  }
  submitting.value = true
  try {
    await apiFetch('/api/blacklist', { method: 'POST', body: { ...form } })
    message.success('已加入黑名单')
    form.tg_user_id = ''
    form.reason = ''
    modalVisible.value = false
    await loadList()
  } catch (err) {
    message.error(err.message)
  } finally {
    submitting.value = false
  }
}

onMounted(loadList)
</script>
