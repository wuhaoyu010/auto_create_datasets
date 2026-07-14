<template>
  <el-dialog
    v-model="visible"
    :title="title"
    width="90%"
    top="2vh"
    class="image-previewer-dialog"
    @close="handleClose"
  >
    <div class="image-previewer">
      <!-- 左翻页按钮 -->
      <button
        class="nav-btn nav-btn--prev"
        :disabled="currentIndex <= 0"
        @click="goPrev"
        title="上一张 (D/左箭头)"
      >
        <el-icon><ArrowLeft /></el-icon>
      </button>

      <!-- 图片区域 -->
      <div class="image-container">
        <img
          v-if="currentPath"
          :src="currentUrl"
          :alt="`图片 ${currentIndex + 1}`"
          class="preview-image"
        />
        <div v-else-if="loadingMore" class="loading-state">
          <el-icon class="is-pulsing"><Loading /></el-icon>
          <span>加载中...</span>
        </div>
        <div v-else class="empty-state">
          <el-icon><PictureFilled /></el-icon>
          <span>无图片</span>
        </div>
      </div>

      <!-- 右翻页按钮 -->
      <button
        class="nav-btn nav-btn--next"
        :disabled="isLastImage"
        @click="goNext"
        title="下一张 (F/右箭头)"
      >
        <el-icon v-if="loadingMore"><Loading /></el-icon>
        <el-icon v-else><ArrowRight /></el-icon>
      </button>

      <!-- 底部信息栏 -->
      <div class="info-bar">
        <span class="index-info">{{ currentIndex + 1 }} / {{ totalCount }}</span>
        <span v-if="loadingMore" class="loading-hint">加载中</span>
      </div>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
/**
 * 图片预览组件 - 支持无限翻页
 *
 * 功能：
 * - 键盘快捷键：D/左箭头 → 上一张，F/右箭头 → 下一张
 * - 无限翻页：到达已加载末尾时自动调用 loadMore 加载下一批
 * - 索引显示：当前/总数（基于 totalCount，而非已加载数量）
 *
 * Props:
 * - visible: 是否显示
 * - paths: 当前已加载的图片路径数组
 * - currentIndex: 当前图片索引
 * - totalCount: 服务端总数（用于显示和判断是否有更多）
 * - loadMore: 加载更多图片的回调，返回新路径数组
 * - title: 对话框标题
 */
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { ArrowLeft, ArrowRight, PictureFilled, Loading } from '@element-plus/icons-vue'
import { filePathToUrl } from '@/services/api'

const props = withDefaults(
  defineProps<{
    visible: boolean
    paths: string[]
    currentIndex: number
    totalCount: number
    loadMore?: () => Promise<string[]>
    title?: string
  }>(),
  {
    visible: false,
    paths: () => [],
    currentIndex: 0,
    totalCount: 0,
    loadMore: undefined,
    title: '图片预览',
  }
)

const emit = defineEmits<{
  (e: 'update:visible', value: boolean): void
  (e: 'update:currentIndex', value: number): void
  (e: 'paths-appended', newPaths: string[]): void
}>()

// 内部维护的完整路径列表（随加载追加）
const allPaths = ref<string[]>([])
const loadingMore = ref(false)

// 同步 paths 到 allPaths（首次打开或 paths 变化时）
watch(
  () => props.paths,
  (newPaths) => {
    // 如果新 paths 比当前 allPaths 短，说明是新的预览会话
    if (newPaths.length <= allPaths.value.length && newPaths.length > 0) {
      // 检查是否是全新的数据（前几项不同）
      const isSameData = newPaths.every((p, i) => p === allPaths.value[i])
      if (!isSameData) {
        allPaths.value = [...newPaths]
      }
    } else if (newPaths.length > allPaths.value.length) {
      // paths 增长了，追加新项
      const existingSet = new Set(allPaths.value)
      const appended = newPaths.filter((p) => !existingSet.has(p))
      if (appended.length > 0) {
        allPaths.value.push(...appended)
      }
    } else if (allPaths.value.length === 0) {
      // 初始化
      allPaths.value = [...newPaths]
    }
  },
  { immediate: true }
)

// 对话框打开时重置 allPaths
watch(
  () => props.visible,
  (newVal) => {
    if (newVal) {
      allPaths.value = [...props.paths]
    }
  }
)

const visible = computed({
  get: () => props.visible,
  set: (val) => emit('update:visible', val),
})
const currentIndex = computed({
  get: () => props.currentIndex,
  set: (val) => emit('update:currentIndex', val),
})

const currentPath = computed(() => {
  if (allPaths.value.length === 0) return ''
  return allPaths.value[currentIndex.value] || ''
})

const currentUrl = computed(() => filePathToUrl(currentPath.value))

// 是否已到最后一张（包括未加载的）
const isLastImage = computed(() => {
  if (loadingMore.value) return true // 加载中禁用按钮
  return currentIndex.value >= props.totalCount - 1
})

// 翻页操作
function goPrev() {
  if (currentIndex.value > 0) {
    currentIndex.value--
  }
}

async function goNext() {
  if (currentIndex.value >= props.totalCount - 1) return

  // 当前已到已加载数据末尾，尝试加载更多
  if (currentIndex.value >= allPaths.value.length - 1 && props.loadMore) {
    loadingMore.value = true
    try {
      const newPaths = await props.loadMore()
      if (newPaths.length > 0) {
        allPaths.value.push(...newPaths)
        emit('paths-appended', newPaths)
      }
    } finally {
      loadingMore.value = false
    }
  }

  // 加载完成后前进
  if (currentIndex.value < allPaths.value.length - 1) {
    currentIndex.value++
  }
}

// 键盘事件处理
function handleKeydown(e: KeyboardEvent) {
  if (!props.visible) return

  if (e.key === 'd' || e.key === 'D' || e.key === 'ArrowLeft') {
    e.preventDefault()
    goPrev()
  } else if (e.key === 'f' || e.key === 'F' || e.key === 'ArrowRight') {
    e.preventDefault()
    goNext()
  }
}

function handleClose() {
  emit('update:visible', false)
}

watch(
  () => props.visible,
  (newVal) => {
    if (newVal) {
      window.addEventListener('keydown', handleKeydown)
    } else {
      window.removeEventListener('keydown', handleKeydown)
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<style scoped lang="scss">
.image-previewer-dialog {
  :deep(.el-dialog__body) {
    padding: 0;
  }
}

.image-previewer {
  position: relative;
  width: 100%;
  height: 80vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-dark, #1a1a1a);
}

.nav-btn {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  width: 48px;
  height: 48px;
  border: none;
  background: rgba(255, 255, 255, 0.15);
  color: #fff;
  border-radius: 50%;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
  z-index: 100;
  pointer-events: auto;

  &:hover:not(:disabled) {
    background: rgba(255, 255, 255, 0.25);
    transform: translateY(-50%) scale(1.1);
  }

  &:disabled {
    opacity: 0.3;
    cursor: not-allowed;
  }

  .el-icon {
    font-size: 24px;
  }
}

.nav-btn--prev {
  left: 20px;
}

.nav-btn--next {
  right: 20px;
}

.image-container {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px 80px;
  pointer-events: none;
}

.preview-image {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: 4px;
  pointer-events: auto;
}

.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: #999;

  .el-icon {
    font-size: 36px;
  }
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #666;

  .el-icon {
    font-size: 48px;
  }
}

.info-bar {
  position: absolute;
  bottom: 20px;
  left: 50%;
  transform: translateX(-50%);
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  padding: 8px 16px;
  border-radius: 20px;
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.index-info {
  font-family: 'Consolas', monospace;
}

.loading-hint {
  font-size: 12px;
  color: #aaa;
  animation: pulse 1.5s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}
</style>