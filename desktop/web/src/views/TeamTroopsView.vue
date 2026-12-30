<script setup>
import { computed, h, ref, watch } from 'vue'
import { useMessage } from 'naive-ui'
import { api } from '../api'
import { store, loadTeamsInSave } from '../store'
import { useTableMaxHeight } from '../useTableMaxHeight'
import { useTroopKindLabel } from '../useTroopKindLabel'

const { troopKindLabel, troopKindTitle } = useTroopKindLabel()
const message = useMessage()

const layoutRef = ref(null)
const loading = ref(false)
const tableMaxHeight = useTableMaxHeight(layoutRef, 220)

const saveTroops = computed(() => store.teamsInSaveName === store.current ? store.teamsInSave : [])
const selectedIds = ref([])
watch(() => store.current, () => { selectedIds.value = [] })
watch(saveTroops, (rows) => {
  const available = new Set(rows.filter((row) => !row.destroyed).map((row) => String(row.troopId)))
  selectedIds.value = selectedIds.value.filter((id) => available.has(String(id)))
})

const reviewOpen = ref(false)
const requesting = ref(false)
const preview = ref(null)
const result = ref(null)
const previewUpdated = ref(false)
let refillRequest

const reviewRows = computed(() => result.value?.updated || preview.value?.rows || [])
const readyCount = computed(() => reviewRows.value.filter((row) => row.canRefill).length)
const numberLabel = (n) => typeof n === 'number' && Number.isFinite(n) ? n.toLocaleString('zh-CN') : '—'

async function previewRefill() {
  if (requesting.value || !store.current || !selectedIds.value.length) return
  refillRequest = { name: store.current, troop_ids: [...selectedIds.value] }
  requesting.value = true
  try {
    const data = await api('/api/teams/refill/preview', refillRequest)
    if (store.current !== refillRequest.name) return
    preview.value = data.preview
    result.value = null
    previewUpdated.value = false
    reviewOpen.value = true
  } catch (e) {
    message.error(e.message || '补员预览失败')
  } finally {
    requesting.value = false
  }
}

async function confirmRefill() {
  if (requesting.value || !preview.value || !readyCount.value || result.value) return
  requesting.value = true
  try {
    const data = await api('/api/teams/refill', { ...refillRequest, preview: preview.value })
    if (data.stale) {
      preview.value = data.preview
      previewUpdated.value = true
      return
    }
    result.value = data
    if (store.current === data.name && data.updated.length) {
      selectedIds.value = []
      await loadTeamsInSave()
    }
  } catch (e) {
    message.error(e.message || '补员写入失败')
  } finally {
    requesting.value = false
  }
}

async function reload() {
  loading.value = true
  try {
    await loadTeamsInSave()
  } finally {
    loading.value = false
  }
}

const saveTroopColumns = [
  { type: 'selection', width: 40, disabled: (r) => r.destroyed || !r.troopId },
  { title: '主将', key: 'name', width: 112, ellipsis: { tooltip: true } },
  { title: '副将1', key: 'g1', width: 96, ellipsis: { tooltip: true }, render: (r) => r.generals_cn?.[1] || '—' },
  { title: '副将2', key: 'g2', width: 96, ellipsis: { tooltip: true }, render: (r) => r.generals_cn?.[2] || '—' },
  {
    title: '兵种',
    key: 'troopKindId',
    width: 96,
    ellipsis: { tooltip: true },
    render: (r) => {
      const label = r.troopKindCn || troopKindLabel(r.troopKindId)
      const title = troopKindTitle(r.troopKindId)
      return h('span', { title }, label)
    },
  },
  { title: '现役兵力', key: 'healthyNum', width: 96, align: 'right', render: (r) => numberLabel(r.healthyNum) },
  { title: '伤兵', key: 'injuriedNum', width: 80, align: 'right', render: (r) => numberLabel(r.injuriedNum) },
  { title: '原编制', key: 'staffing', width: 96, align: 'right', render: (r) => numberLabel(r.staffing) },
  { title: '游戏编组', key: 'gameTeamId', width: 80, render: (r) => (r.gameTeamId ? r.gameTeamId : '—') },
  { title: '部队编号', key: 'troopId', width: 112 },
]
const tableWidth = saveTroopColumns.reduce((width, column) => width + column.width, 0)
</script>

<template>
  <div ref="layoutRef" class="page-fill team-troops-page">
    <p class="hint">
      勾选需要补员的部队。补员以各队在存档中的原编制为上限，补满现役并清零伤兵。
    </p>

    <section class="panel-surface team-troops-panel">
      <div class="team-troops-head">
        <n-text depth="3">共 {{ saveTroops.length }} 支 · 已选 {{ selectedIds.length }} 支</n-text>
        <div class="team-troops-actions">
          <n-button size="small" quaternary :loading="loading" @click="reload">刷新</n-button>
          <n-button size="small" type="primary" :disabled="!selectedIds.length || loading"
            :loading="requesting && !reviewOpen" @click="previewRefill">预览补员</n-button>
        </div>
      </div>
      <n-data-table
        striped
        size="small"
        class="team-troops-table"
        :loading="loading"
        :max-height="tableMaxHeight"
        :scroll-x="tableWidth"
        :columns="saveTroopColumns"
        :data="saveTroops"
        :row-key="(r) => String(r.troopId)"
        v-model:checked-row-keys="selectedIds"
      />
    </section>

    <n-modal v-model:show="reviewOpen" preset="card" class="refill-modal"
      :title="result ? '补员结果' : '补员预览'" :closable="!requesting"
      :mask-closable="false" :close-on-esc="!requesting">
      <template v-if="preview">
        <p class="refill-target">目标存档 <strong>{{ result?.name || preview.name }}</strong></p>
        <n-alert v-if="previewUpdated && !result" type="warning" class="refill-notice">
          存档已变化，尚未写入。请核对更新后的预览再确认。
        </n-alert>
        <p class="refill-summary" aria-live="polite">
          {{ result ? '已修改' : '可补员' }} {{ readyCount }} 支 · 跳过 {{ preview.rows.length - readyCount }} 支
        </p>
        <div v-if="reviewRows.length" class="refill-scroll" role="region" aria-label="逐支部队的补员情况" tabindex="0">
          <n-table size="small" :bordered="false">
            <thead>
              <tr>
                <th scope="col">部队</th><th scope="col">原编制</th><th scope="col">{{ result ? '补员前兵力' : '当前兵力' }}</th>
                <th scope="col">伤兵</th><th scope="col">补员后兵力</th><th scope="col">状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in reviewRows" :key="row.troopId">
                <td>
                  <strong>{{ row.name || '—' }}</strong>
                  <div class="hint">#{{ row.troopId }}<template v-if="row.troopKindCn"> · {{ row.troopKindCn }}</template></div>
                </td>
                <td class="refill-number">{{ numberLabel(row.staffing) }}</td>
                <td class="refill-number">{{ numberLabel(row.healthyNum) }}</td>
                <td class="refill-number">
                  {{ numberLabel(row.injuriedNum) }}<template v-if="row.canRefill"> → {{ numberLabel(row.afterInjuriedNum) }}</template>
                </td>
                <td class="refill-number">{{ numberLabel(row.afterHealthyNum) }}</td>
                <td>
                  <n-tag v-if="row.canRefill" type="success" size="small" :bordered="false">
                    {{ result ? '已写入' : '可补员' }}
                  </n-tag>
                  <span v-else>{{ row.reason }}</span>
                </td>
              </tr>
            </tbody>
          </n-table>
        </div>
        <p v-if="result && readyCount" class="hint refill-notice">回游戏主菜单后重新加载该存档，期间不要保存。</p>
      </template>
      <template #footer>
        <div class="team-troops-actions">
          <n-button :disabled="requesting" @click="reviewOpen = false">{{ result || !readyCount ? '关闭' : '取消' }}</n-button>
          <n-button v-if="!result && readyCount" type="primary" :loading="requesting" @click="confirmRefill">
            确认补员 {{ readyCount }} 支
          </n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<style scoped>
.team-troops-page {
  min-height: 0;
}

.team-troops-panel {
  flex: 1 1 auto;
  min-height: 0;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.team-troops-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

.team-troops-actions { display: flex; justify-content: flex-end; gap: 8px; }

.team-troops-table {
  flex: 1 1 auto;
  min-height: 0;
}

.refill-modal { width: min(800px, calc(100vw - 32px)); }
.refill-target, .refill-summary, .refill-notice { margin: 0 0 12px; }
.refill-target { overflow-wrap: anywhere; }
.refill-notice:last-child { margin: 12px 0 0; }
.refill-scroll {
  max-height: min(50dvh, 420px);
  overflow: auto;
  border: 1px solid var(--app-border);
  border-radius: var(--app-radius-sm);
}
.refill-scroll :deep(table) { min-width: 620px; }
.refill-scroll :deep(th) { position: sticky; top: 0; }
.refill-number { white-space: nowrap; }
</style>
