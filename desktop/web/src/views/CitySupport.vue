<script setup>
import { computed, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { api } from '../api'
import { store, loadCities } from '../store'

const props = defineProps({ keys: { type: Array, required: true } })
const message = useMessage()
const open = ref(false)
const pending = ref(false)
const preview = ref(null)
const result = ref(null)
const stale = ref(false)
let request
const ready = computed(() => preview.value?.rows.filter((row) => row.changed).length || 0)

async function review(action) {
  request = { name: store.current, action, keys: [...props.keys] }
  pending.value = true
  try {
    const data = await api('/api/cities/support/preview', request)
    if (store.current !== request.name) return
    preview.value = data.preview
    result.value = null
    stale.value = false
    open.value = true
  } catch (e) {
    message.error(e.message)
  } finally {
    pending.value = false
  }
}

async function apply() {
  if (pending.value || result.value || !ready.value) return
  pending.value = true
  try {
    const data = await api('/api/cities/support', { ...request, preview: preview.value })
    if (data.stale) {
      preview.value = data.preview
      stale.value = true
    } else {
      result.value = data
      if (store.current === data.name) await loadCities()
    }
  } catch (e) {
    message.error(e.message)
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <n-space :size="8">
    <n-button size="small" :disabled="pending || !store.current || !keys.length" @click="review('repair')">修城墙</n-button>
    <n-button size="small" :disabled="pending || !store.current || keys.length !== 1" @click="review('priority')">设为优先供粮城</n-button>
  </n-space>
  <n-modal v-model:show="open" preset="card" :mask-closable="false" :closable="!pending" :close-on-esc="!pending"
    :title="result ? '城市经营结果' : '城市经营预览'" style="width:min(640px, calc(100vw - 32px))">
    <template v-if="preview">
      <n-space vertical>
        <div>目标存档 <strong>{{ preview.name }}</strong></div>
        <p v-if="preview.action === 'priority'" class="hint">每个势力可记录一座优先供粮城。此操作调整供粮优先级。</p>
        <n-alert v-if="stale && !result" type="warning">存档已变化，请核对最新结果后再确认。</n-alert>
        <p v-if="result" class="hint">已更新 {{ result.updated.length }} 座城市。进游戏后重新读档查看。</p>
        <div style="max-height:45dvh;overflow:auto">
          <n-table size="small">
            <thead><tr><th scope="col">城市</th><th scope="col">变更</th></tr></thead>
            <tbody><tr v-for="row in preview.rows" :key="row.key">
              <td>{{ row.name }}</td>
              <td>{{ row.reason || `${row.before} → ${row.after}` }}</td>
            </tr></tbody>
          </n-table>
        </div>
      </n-space>
    </template>
    <template #footer>
      <n-space justify="end">
        <n-button :disabled="pending" @click="open = false">{{ result || !ready ? '关闭' : '取消' }}</n-button>
        <n-button v-if="ready && !result" type="primary" :loading="pending" @click="apply">确认写入</n-button>
      </n-space>
    </template>
  </n-modal>
</template>
