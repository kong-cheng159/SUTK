<script setup>
import { ref } from 'vue'
import { store } from '../store'

const article = ref(null)

function jumpToSection(id) {
  const heading = article.value?.querySelector(`#${id}`)
  heading?.focus({ preventScroll: true })
  heading?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <div class="guide-scroll">
    <div class="guide-layout">
      <nav v-if="store.guide.sections.length" class="panel-surface guide-toc" aria-label="章节目录">
        <h2>章节目录</h2>
        <ol>
          <li v-for="section in store.guide.sections" :key="section.id">
            <a :href="`#${section.id}`" @click.prevent="jumpToSection(section.id)">{{ section.label }}</a>
          </li>
        </ol>
      </nav>
      <article ref="article" class="panel-surface guide-document" v-html="store.guide.html" />
    </div>
  </div>
</template>

<style scoped>
.guide-scroll {
  flex: 1 1 0;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scroll-padding-block-start: 16px;
  padding-inline-end: 8px;
}

.guide-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(192px, 240px);
  gap: 16px;
  align-items: start;
  max-width: 1200px;
  margin-inline: auto;
  padding-bottom: 16px;
}

.guide-toc {
  grid-column: 2;
  grid-row: 1;
  position: sticky;
  top: 8px;
  max-height: calc(100dvh - 160px);
  overflow: auto;
  padding: 16px;
}

.guide-toc h2 {
  margin: 0 0 8px;
  font-size: 14px;
}

.guide-toc ol {
  list-style: none;
  margin: 0;
  padding: 0;
}

.guide-toc a {
  display: block;
  padding: 4px 8px;
  border-radius: 4px;
  color: var(--app-ink-muted);
  text-decoration: none;
  overflow-wrap: anywhere;
}

.guide-toc a:hover {
  color: var(--app-accent-deep);
  background: var(--app-accent-soft);
  text-decoration: underline;
}

.guide-document {
  grid-column: 1;
  grid-row: 1;
  min-width: 0;
  padding: 24px 32px;
  line-height: 1.7;
  overflow-wrap: break-word;
}

.guide-document :deep(h2) { margin: 0 0 16px; font-size: 22px; line-height: 1.3; }
.guide-document :deep(h3) { margin: 32px 0 12px; font-size: 18px; line-height: 1.4; }
.guide-document :deep(h4),
.guide-document :deep(h5) { margin: 16px 0 8px; font-size: 15px; }
.guide-document :deep(p),
.guide-document :deep(ul),
.guide-document :deep(ol) { margin-block: 8px; }
.guide-document :deep(hr) { margin: 24px 0; border: 0; border-top: 1px solid var(--app-border); }
.guide-document :deep(.md-table) { overflow-x: auto; margin-block: 12px 16px; }
.guide-document :deep(table) { width: 100%; border-collapse: collapse; font-size: 13px; text-align: left; }
.guide-document :deep(th),
.guide-document :deep(td) { padding: 8px 12px; border-bottom: 1px solid var(--app-border); vertical-align: top; }
.guide-document :deep(th) { background: var(--app-surface-muted); color: var(--app-ink-muted); }
.guide-document :deep(td:first-child) { min-width: 7rem; }
.guide-document :deep(code) { font: 12px Consolas, monospace; background: var(--app-surface-muted); overflow-wrap: anywhere; }
.guide-document :deep(pre) { overflow: auto; padding: 12px; border-radius: 8px; background: var(--app-surface-muted); }
.guide-document :deep(blockquote) { margin: 16px 0; padding: 8px 16px; border-inline-start: 3px solid var(--app-border-focus); color: var(--app-ink-muted); }

@media (max-width: 1040px) {
  .guide-layout { grid-template-columns: minmax(0, 1fr); }
  .guide-toc { position: static; grid-area: auto; max-height: 176px; }
  .guide-document { grid-area: auto; padding: 16px; }
}
</style>
