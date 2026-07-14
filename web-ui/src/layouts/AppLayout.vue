<template>
  <div class="app-layout">
    <!-- 侧边栏 -->
    <aside class="app-sidebar" :class="{ collapsed: isCollapsed }">
      <div class="app-sidebar__header">
        <div class="app-sidebar__logo">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none">
            <rect width="28" height="28" rx="6" fill="#4F46E5"/>
            <path d="M8 18L12 10L16 14L20 8" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
            <circle cx="20" cy="8" r="2" fill="white"/>
          </svg>
          <span v-show="!isCollapsed" class="app-sidebar__title">SynthData</span>
        </div>
      </div>

      <nav class="app-sidebar__nav">
        <div v-for="group in navGroups" :key="group.label" class="app-sidebar__group">
          <div v-show="!isCollapsed" class="app-sidebar__group-label">{{ group.label }}</div>
          <router-link
            v-for="item in group.items"
            :key="item.path"
            :to="item.path"
            class="app-sidebar__item"
            :class="{ active: isActive(item.path) }"
          >
            <el-icon class="app-sidebar__icon"><component :is="item.icon" /></el-icon>
            <span v-show="!isCollapsed" class="app-sidebar__text">{{ item.label }}</span>
          </router-link>
        </div>
      </nav>

      <div class="app-sidebar__footer">
        <button class="app-sidebar__toggle" @click="isCollapsed = !isCollapsed">
          <el-icon><Fold v-if="!isCollapsed" /><Expand v-else /></el-icon>
        </button>
      </div>
    </aside>

    <!-- 主内容区 -->
    <div class="app-main">
      <!-- 顶部栏 -->
      <header class="app-header">
        <div class="app-header__left">
          <el-breadcrumb separator="/">
            <el-breadcrumb-item :to="{ path: '/' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item v-for="crumb in breadcrumbs" :key="crumb.path" :to="crumb.path">
              {{ crumb.label }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="app-header__right">
          <el-tooltip content="刷新" placement="bottom">
            <el-button text circle @click="handleRefresh">
              <el-icon><Refresh /></el-icon>
            </el-button>
          </el-tooltip>
          <el-tooltip content="文档" placement="bottom">
            <el-button text circle>
              <el-icon><Document /></el-icon>
            </el-button>
          </el-tooltip>
        </div>
      </header>

      <!-- 内容 -->
      <main class="app-content">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, markRaw } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  FolderOpened, DataAnalysis, List, View,
  Refresh, Document, Fold, Expand, Plus, Picture,
  Files
} from '@element-plus/icons-vue'

interface NavItem {
  path: string
  label: string
  icon: any
}

interface NavGroup {
  label: string
  items: NavItem[]
}

const route = useRoute()
const router = useRouter()
const isCollapsed = ref(false)

const handleRefresh = () => {
  router.go(0)
}

const navGroups: NavGroup[] = [
  {
    label: '数据集合成',
    items: [
      { path: '/synthesis/projects', label: '项目管理', icon: markRaw(FolderOpened) },
      { path: '/synthesis/jobs', label: '批量作业', icon: markRaw(DataAnalysis) },
      { path: '/synthesis/review-list', label: '审核队列', icon: markRaw(View) },
    ]
  },
  {
    label: '素材与数据集',
    items: [
      { path: '/assets', label: '素材库', icon: markRaw(Picture) },
      { path: '/datasets', label: '数据集管理', icon: markRaw(Files) },
    ]
  },
  {
    label: '快速验证',
    items: [
      { path: '/tasks/create', label: '单张合成', icon: markRaw(Plus) },
      { path: '/reviews', label: '复核队列', icon: markRaw(List) },
    ]
  }
]

const isActive = (path: string) => {
  return route.path.startsWith(path)
}

const breadcrumbs = computed(() => {
  const matched = route.matched.filter(r => r.meta?.title)
  return matched.map(r => ({
    path: r.path,
    label: r.meta.title as string
  }))
})
</script>

<style scoped lang="scss">
.app-layout {
  display: flex;
  min-height: 100vh;
  background-color: var(--color-bg);
}

/* 侧边栏 */
.app-sidebar {
  width: var(--sidebar-width);
  background-color: var(--color-sidebar-bg);
  display: flex;
  flex-direction: column;
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  z-index: 1000;
  transition: width var(--transition-base);

  &.collapsed {
    width: var(--sidebar-collapsed-width);
  }

  &__header {
    height: var(--header-height);
    display: flex;
    align-items: center;
    padding: 0 var(--space-lg);
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  }

  &__logo {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
  }

  &__title {
    font-size: var(--font-size-lg);
    font-weight: var(--font-weight-bold);
    color: #FFFFFF;
    letter-spacing: -0.02em;
  }

  &__nav {
    flex: 1;
    overflow-y: auto;
    padding: var(--space-md) 0;

    &::-webkit-scrollbar {
      width: 4px;
    }

    &::-webkit-scrollbar-thumb {
      background: rgba(255, 255, 255, 0.1);
      border-radius: 4px;
    }
  }

  &__group {
    margin-bottom: var(--space-lg);
  }

  &__group-label {
    padding: var(--space-xs) var(--space-lg);
    font-size: 11px;
    font-weight: var(--font-weight-semibold);
    color: var(--color-sidebar-icon);
    text-transform: uppercase;
    letter-spacing: 0.08em;
  }

  &__item {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
    padding: var(--space-sm) var(--space-lg);
    margin: 2px var(--space-sm);
    border-radius: var(--radius-md);
    color: var(--color-sidebar-text);
    text-decoration: none;
    font-size: var(--font-size-base);
    font-weight: var(--font-weight-medium);
    transition: all var(--transition-fast);
    position: relative;

    &:hover {
      background-color: var(--color-sidebar-hover);
      color: var(--color-sidebar-text-active);
    }

    &.active {
      background-color: var(--color-sidebar-active);
      color: var(--color-sidebar-text-active);
      box-shadow: 0 2px 8px rgba(79, 70, 229, 0.3);
    }

    .collapsed & {
      justify-content: center;
      padding: var(--space-sm);
    }
  }

  &__icon {
    font-size: 18px;
    flex-shrink: 0;
  }

  &__text {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  &__footer {
    padding: var(--space-sm);
    border-top: 1px solid rgba(255, 255, 255, 0.05);
  }

  &__toggle {
    width: 100%;
    padding: var(--space-sm);
    background: none;
    border: none;
    color: var(--color-sidebar-text);
    cursor: pointer;
    border-radius: var(--radius-md);
    display: flex;
    align-items: center;
    justify-content: center;
    transition: background var(--transition-fast);

    &:hover {
      background-color: var(--color-sidebar-hover);
    }
  }
}

/* 主内容 */
.app-main {
  flex: 1;
  margin-left: var(--sidebar-width);
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  transition: margin-left var(--transition-base);

  .collapsed ~ & {
    margin-left: var(--sidebar-collapsed-width);
  }
}

.app-header {
  height: var(--header-height);
  background-color: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--space-xl);
  position: sticky;
  top: 0;
  z-index: 100;

  &__left {
    display: flex;
    align-items: center;
    gap: var(--space-md);
  }

  &__right {
    display: flex;
    align-items: center;
    gap: var(--space-xs);
  }
}

.app-content {
  flex: 1;
  padding: 0;
}
</style>
