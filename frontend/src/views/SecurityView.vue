<template>
  <n-card title="修改管理员密码" style="max-width: 520px">
    <n-form label-placement="top" @submit.prevent="submit">
      <n-form-item label="当前原密码">
        <n-input v-model:value="form.old_password" type="password" show-password-on="click" placeholder="请输入原密码" />
      </n-form-item>
      <n-form-item label="新密码（至少 4 位）">
        <n-input v-model:value="form.new_password" type="password" show-password-on="click" placeholder="请输入新密码" />
      </n-form-item>
      <n-form-item label="确认新密码">
        <n-input v-model:value="form.confirm_password" type="password" show-password-on="click" placeholder="请再次输入新密码" />
      </n-form-item>
      <n-button type="primary" attr-type="submit" :loading="loading">更新密码</n-button>
    </n-form>
  </n-card>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { apiFetch } from '../api'

const message = useMessage()
const loading = ref(false)
const form = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const submit = async () => {
  if (!form.old_password || !form.new_password) {
    message.warning('请填写完整')
    return
  }
  if (form.new_password.length < 4) {
    message.warning('新密码至少 4 位')
    return
  }
  if (form.new_password !== form.confirm_password) {
    message.warning('两次输入的新密码不一致')
    return
  }
  loading.value = true
  try {
    const res = await apiFetch('/api/auth/change-password', {
      method: 'POST',
      body: { old_password: form.old_password, new_password: form.new_password },
    })
    message.success(res.message)
    form.old_password = ''
    form.new_password = ''
    form.confirm_password = ''
  } catch (err) {
    message.error(err.message)
  } finally {
    loading.value = false
  }
}
</script>
