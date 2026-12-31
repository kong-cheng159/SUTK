<script setup>
import { useModWorkspace, modTitle } from './ModsWorkspaceShared'
const { entries, enabled, conflicts, changed, unreadable, loading } = useModWorkspace()
</script>

<template>
  <div class="mod-workspace-page">
    <header class="workspace-hero">
      <div><p class="eyebrow">MOD WORKSPACE / OVERVIEW</p><h1>Mod 总览</h1><p>先看状态，再进入库、启用配置或冲突检查。</p></div>
      <n-tag :type="loading ? 'warning' : 'success'" round>{{ loading ? '正在同步' : '状态已同步' }}</n-tag>
    </header>
    <section class="stat-grid">
      <article><span>本地 Mod</span><strong>{{ entries.length }}</strong><small>已登记到本机库</small></article>
      <article class="good"><span>当前启用</span><strong>{{ enabled.length }}</strong><small>可在启用配置中复核</small></article>
      <article class="warn"><span>资源冲突</span><strong>{{ conflicts.length }}</strong><small>建议启用前先处理</small></article>
      <article class="attention"><span>需核对</span><strong>{{ changed.length + unreadable.length }}</strong><small>文件变化或 Pak 不可读</small></article>
    </section>
    <section class="panel-surface"><div class="section-title"><div><p class="eyebrow">RECENT LIBRARY</p><h2>本地 Mod 快照</h2></div><span>共 {{ entries.length }} 个</span></div>
      <n-empty v-if="!entries.length" description="还没有导入 Mod，请先进入 Mod 库" />
      <div v-else class="snapshot-list"><div v-for="row in entries.slice(0, 6)" :key="row.id" class="snapshot-row"><strong>{{ modTitle(row) }}</strong><n-tag size="small" :type="row.state === 'enabled' ? 'success' : 'default'" round>{{ row.state === 'enabled' ? '已启用' : '未启用' }}</n-tag><span>{{ row.tables?.length || 0 }} 张表</span></div></div>
    </section>
  </div>
</template>

<style scoped>
.mod-workspace-page{display:flex;flex-direction:column;gap:18px;max-width:1280px;padding-bottom:28px}.workspace-hero{display:flex;align-items:center;justify-content:space-between;gap:20px}.eyebrow{margin:0 0 6px;color:#73909e;font-size:11px;font-weight:800;letter-spacing:.12em}.workspace-hero h1{margin:0;color:#152a35;font-size:32px}.workspace-hero p:not(.eyebrow){margin:8px 0 0;color:#6a7d86}.stat-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.stat-grid article{padding:18px;border:1px solid #dce7eb;border-radius:14px;background:#fff}.stat-grid span,.stat-grid small{display:block;color:#7b8c93;font-size:12px}.stat-grid strong{display:block;margin:8px 0 3px;color:#263c46;font-size:30px;line-height:1}.stat-grid .good strong{color:#228c72}.stat-grid .warn strong{color:#ba741f}.stat-grid .attention strong{color:#a35b2d}.panel-surface{padding:20px 22px;border:1px solid #dce7eb;border-radius:14px;background:#fff}.section-title{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e4ecef;padding-bottom:12px}.section-title h2{margin:0;color:#203640;font-size:18px}.section-title>span{color:#87979d;font-size:12px}.snapshot-list{display:flex;flex-direction:column}.snapshot-row{display:grid;grid-template-columns:1fr auto auto;gap:16px;align-items:center;padding:14px 0;border-bottom:1px solid #edf2f3}.snapshot-row:last-child{border-bottom:0}.snapshot-row strong{color:#203640}.snapshot-row span{color:#7b8c93;font-size:12px}@media(max-width:760px){.workspace-hero{align-items:flex-start;flex-direction:column}.stat-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.snapshot-row{grid-template-columns:1fr auto}.snapshot-row span{grid-column:1/-1}}
</style>
