import { computed, onMounted, ref } from 'vue'
import { api } from '../api'

export function useModWorkspace() {
  const entries = ref([])
  const unreadable = ref([])
  const loading = ref(false)
  const gamePath = ref(localStorage.getItem('sutk-mods-paks') || '')
  const gameVersion = ref(localStorage.getItem('sutk-mods-version') || '')

  const enabled = computed(() => entries.value.filter((item) => item.state === 'enabled'))
  const conflicts = computed(() => entries.value.filter((item) => item.conflicts?.length || item.libraryConflicts?.length))
  const changed = computed(() => entries.value.filter((item) => item.state === 'changed'))

  async function refresh(path = gamePath.value.trim()) {
    loading.value = true
    try {
      let data
      try {
        data = await api(`/api/mods${path ? `?game_path=${encodeURIComponent(path)}` : ''}`)
      } catch (error) {
        // A stale local game path should not make the library disappear.
        // Retry without an install target so profile/library pages still show local packages.
        if (!path) throw error
        data = await api('/api/mods')
      }
      entries.value = (data.mods || []).filter((row) => !isMildVariant(row)).map(filterMildConflicts)
      unreadable.value = data.unreadable || []
    } finally {
      loading.value = false
    }
  }

  function rememberPath() {
    localStorage.setItem('sutk-mods-paks', gamePath.value.trim())
    localStorage.setItem('sutk-mods-version', gameVersion.value.trim())
  }

  onMounted(() => refresh())

  return { entries, unreadable, loading, gamePath, gameVersion, enabled, conflicts, changed, refresh, rememberPath }
}

export function isMildVariant(row) {
  const name = String(row?.name || '').toLowerCase()
  return name.includes('combined_mild') || name.includes('office_mild')
}

function filterMildConflicts(row) {
  return {
    ...row,
    conflicts: (row.conflicts || []).filter((item) => !isMildVariant({ name: item.file })),
    libraryConflicts: (row.libraryConflicts || []).filter((item) => !isMildVariant({ name: item.file })),
  }
}

export function modTitle(row) {
  const labels = {
    combined_mild: '五项整合 · 温和档', combined_strong: '五项整合 · 强力档',
    special_troops: '特殊兵种扩编', xiliang_cavalry: '西凉骑兵平衡', granary: '粮仓扩容',
    office_mild: '官职编制 · 温和档', office_strong: '官职编制 · 强力档',
    fast_building: '内政建设加速', HanOffices: '汉系官职扩展',
  }
  const key = Object.keys(labels).find((name) => row.name.toLowerCase().includes(name.toLowerCase()))
  return key ? labels[key] : row.name.replace(/\.pak$/i, '')
}

export function tableLabel(table) {
  return table.replace(/^数据表\s*/u, '').replace(/^dt_/i, '').replace(/_/g, ' ')
}
