<script setup>
import { computed, ref, watch } from 'vue'
import { useMessage } from 'naive-ui'
import { api } from '../api'
import { store } from '../store'
import { STATS, STAT_NAME } from '../constants'

const message = useMessage()
const people = ref([])
const cities = ref([])
const checked = ref([])
const city = ref(null)
const search = ref('')
const idleOnly = ref(true)
const loading = ref(false)
const review = ref(null)
const showReview = ref(false)
const previewPayload = ref(null)

watch(() => store.current, async (name) => {
  people.value = []
  cities.value = []
  checked.value = []
  city.value = null
  showReview.value = false
  if (!name) return
  loading.value = true
  try {
    const data = await api(`/api/generals/dispatch?name=${encodeURIComponent(name)}`)
    if (store.current === name) {
      people.value = data.generals
      cities.value = data.cities.map(({ key, name: label }) => ({ value: key, label }))
    }
  } catch (e) {
    if (store.current === name) message.error(e.message)
  } finally {
    if (store.current === name) loading.value = false
  }
}, { immediate: true })

const visible = computed(() => {
  const query = search.value.trim().toLowerCase()
  return people.value.filter((person) => (!idleOnly.value || !person.reason) &&
    `${person.name} ${person.city} ${person.officialCn}`.toLowerCase().includes(query))
})
watch(visible, (rows) => {
  const ids = new Set(rows.map((row) => row.pid))
  checked.value = checked.value.filter((key) => ids.has(key))
})

const columns = [
  { type: 'selection', width: 40 },
  { title: '武将', key: 'name', width: 108, ellipsis: { tooltip: true } },
  { title: '所在城', key: 'city', width: 100 },
  { title: '官职', key: 'officialCn', width: 116, ellipsis: { tooltip: true } },
  { title: '是否在队', key: 'inTroop', width: 80, render: (r) => r.inTroop ? '在队' : '未在队' },
  ...STATS.map((k) => ({ title: STAT_NAME[k], key: k, width: 64, align: 'right', render: (r) => r.stats[k] ?? '—' })),
  { title: '调任状态', key: 'reason', width: 192, render: (r) => r.reason || '空闲，可预览调任' },
]

async function preview() {
  const name = store.current
  if (!name || !city.value || !checked.value.length || loading.value) return
  loading.value = true
  try {
    const result = await api('/api/generals/dispatch/preview', { name, city_key: city.value, pids: checked.value })
    if (store.current !== name) return
    review.value = result
    previewPayload.value = { name, city_key: city.value, pids: checked.value }
    showReview.value = true
  } catch (e) {
    if (store.current === name) message.error(e.message)
  } finally {
    if (store.current === name) loading.value = false
  }
}

async function applyDispatch() {
  if (!review.value || !previewPayload.value || loading.value) return
  loading.value = true
  try {
    const result = await api('/api/generals/dispatch/apply', { ...previewPayload.value, preview: review.value, commit: true })
    if (result.stale) {
      message.warning('存档已变化，请重新预览')
      return
    }
    showReview.value = false
    message.success(`已写入 ${result.updated?.length || 0} 名武将的调任结果`)
    const data = await api(`/api/generals/dispatch?name=${encodeURIComponent(store.current)}`)
    people.value = data.generals
    cities.value = data.cities.map(({ key, name: label }) => ({ value: key, label }))
    checked.value = []
  } catch (e) {
    message.error(e.message)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="panel-surface dispatch-panel">
    <p class="hint">调任预览按当前存档检查武将状态、部队和任职记录。</p>
    <n-space align="center" :size="8">
      <n-input v-model:value="search" size="small" clearable placeholder="搜索武将、城市或官职" style="width:200px" />
      <n-checkbox v-model:checked="idleOnly">仅显示可调任</n-checkbox>
      <n-select v-model:value="city" size="small" filterable :options="cities" placeholder="选择目标城市" style="width:180px" />
      <n-button type="primary" size="small" :disabled="!city || !checked.length" :loading="loading" @click="preview">预览调任</n-button>
    </n-space>
    <n-data-table v-model:checked-row-keys="checked" :data="visible" :columns="columns" :row-key="(r) => r.pid"
      :scroll-x="1020" :pagination="{ pageSize: 10 }" :loading="loading" size="small" striped />
    <n-modal v-model:show="showReview" preset="card" title="武将调任预览" style="width:min(660px, calc(100vw - 32px))">
      <n-space v-if="review" vertical>
        <div>目标存档 <strong>{{ review.name }}</strong> · 目标城市 <strong>{{ review.target }}</strong></div>
        <p class="hint">此操作只生成调任预览，尚未写入存档。</p>
        <div style="max-height:48dvh;overflow:auto">
          <n-table size="small">
            <thead><tr><th scope="col">武将</th><th scope="col">所在城</th><th scope="col">预览结果</th></tr></thead>
            <tbody><tr v-for="row in review.rows" :key="row.pid">
              <td>{{ row.name }}</td><td>{{ row.city }}</td><td>{{ row.canMove ? `可调任至 ${review.target}` : row.reason }}</td>
            </tr></tbody>
          </n-table>
        </div>
        <n-space justify="end">
          <n-button @click="showReview = false">取消</n-button>
          <n-button type="primary" :loading="loading" :disabled="!review?.rows?.some((row) => row.canMove)" @click="applyDispatch">确认写入</n-button>
        </n-space>
      </n-space>
    </n-modal>
  </section>
</template>

<style scoped>
.dispatch-panel { display:flex; flex-direction:column; gap:16px; padding:16px; min-height:0; overflow:auto; }
</style>
