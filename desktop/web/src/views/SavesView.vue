<script setup>
import { ref, computed } from 'vue'
import { store } from '../store'
import { STATS, STAT_NAME } from '../constants'
import { useTableMaxHeight } from '../useTableMaxHeight'

const listRef = ref(null)
const tableHeight = useTableMaxHeight(listRef)

const modules = computed(() => store.status?.modules || [])
const capLabel = computed(() => store.status?.cap_label || {})
const capKeys = computed(() => Object.keys(store.caps))

const saveScrollX = 40 + 220 + 112 + 152 + 72 + 56

const saveColumns = [
  { type: 'selection', width: 40 },
  { title: '存档', key: 'name', width: 220, ellipsis: { tooltip: true } },
  { title: '势力', key: 'player', width: 112, ellipsis: { tooltip: true } },
  { title: '时间', key: 'time', width: 152 },
  { title: '状态', key: 'state', width: 72, align: 'center' },
  {
    title: '备份',
    key: 'has_orig',
    width: 56,
    align: 'center',
    render: (r) => (r.has_orig ? '有' : '—'),
  },
]

const saveRows = computed(() => store.saves)
const checkedSaveKeys = computed({
  get: () => store.saves.filter((s) => store.saveChecks[s.name]).map((s) => s.name),
  set: (keys) => {
    const set = new Set(keys)
    store.saves.forEach((s) => {
      store.saveChecks[s.name] = set.has(s.name)
    })
  },
})
</script>

<template>
  <div class="page-fill saves-page">
    <n-alert v-if="store.status && store.status.saves_dir_ok === false" type="error" :bordered="false" class="saves-tip">
      存档目录不可用：{{ store.status.saves_dir }}。请到「设置 → 存档路径」修改。
    </n-alert>
    <p v-else class="hint saves-tip">
      勾选存档和模块后再应用。改完请退出到主菜单重新读档。
    </p>

    <div class="saves-layout">
      <section ref="listRef" class="panel-surface saves-list">
        <div class="saves-list-head">
          <n-text strong>存档列表</n-text>
          <n-text depth="3">共 {{ saveRows.length }} 个 · 已选 {{ checkedSaveKeys.length }} 个</n-text>
        </div>
        <n-data-table
          class="saves-table"
          striped
          size="small"
          :max-height="tableHeight"
          :scroll-x="saveScrollX"
          :scrollbar-props="{ contentStyle: 'padding-bottom: 12px' }"
          :columns="saveColumns"
          :data="saveRows"
          :row-key="(r) => r.name"
          v-model:checked-row-keys="checkedSaveKeys"
        />
      </section>

      <aside class="panel-surface saves-side" aria-labelledby="saves-config-title">
        <h2 id="saves-config-title" class="saves-config-title">模块与目标值</h2>
          <div class="saves-config-scroll" tabindex="0" role="region" aria-label="模块与目标值">
            <div class="saves-config-form">
              <n-checkbox-group v-model:value="store.sections" class="saves-modules">
                  <n-checkbox
                    v-for="m in modules"
                    :key="m.key"
                    :value="m.key"
                    :label="m.name"
                  />
              </n-checkbox-group>
              <n-divider style="margin:12px 0" />
              <n-form label-placement="left" label-width="88" size="small">
                <n-form-item v-for="k in capKeys" :key="'c' + k" :label="capLabel[k] || k">
                  <n-input-number v-model:value="store.caps[k]" :show-button="false" style="width:100%" />
                </n-form-item>
                <n-form-item v-for="k in STATS" :key="'s' + k" :label="STAT_NAME[k]">
                  <n-input-number v-model:value="store.stats[k]" :show-button="false" style="width:100%" />
                </n-form-item>
                <n-form-item label="作用范围">
                  <n-select
                    v-model:value="store.scope"
                    :options="[
                      { label: '仅玩家势力', value: 'player' },
                      { label: '所有势力（含 AI）', value: 'all' },
                    ]"
                  />
                </n-form-item>
                <n-form-item label=" ">
                  <n-checkbox v-model:checked="store.force">强制重写</n-checkbox>
                </n-form-item>
              </n-form>
            </div>
          </div>
      </aside>
    </div>

    <footer class="saves-actions-bar">
      <slot name="actions" />
    </footer>
  </div>
</template>

<style scoped>
.saves-tip {
  flex-shrink: 0;
}

.saves-layout {
  flex: 1 1 0;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(232px, 30%);
  grid-template-rows: minmax(0, 1fr);
  gap: 16px;
  overflow: hidden;
}

.saves-list {
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
  box-sizing: border-box;
  overflow: hidden;
}

.saves-list-head {
  flex-shrink: 0;
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.saves-table {
  flex: 1 1 0;
  min-height: 0;
  width: 100%;
}

.saves-side {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}

.saves-config-title {
  margin: 0;
  padding: 16px 16px 8px;
  font-size: 16px;
  font-weight: 600;
}

.saves-config-scroll {
  min-height: 0;
  overflow: auto;
  scrollbar-width: thin;
  overscroll-behavior: contain;
}

.saves-config-form {
  padding: 0 16px 16px;
}

.saves-modules {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(90px, 1fr));
  gap: 8px;
}

.saves-actions-bar {
  flex-shrink: 0;
  padding: 16px;
  border: 1px solid var(--app-border);
  border-radius: var(--app-radius);
  background: var(--app-surface);
  box-shadow: var(--app-shadow-sm);
}

.saves-actions-bar :deep(.save-actions) {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 16px;
}

.saves-table :deep(.n-data-table-wrapper) {
  width: 100%;
}

@media (max-width: 800px) {
  .saves-layout {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: 300px 320px;
    flex: none;
  }
}
</style>
