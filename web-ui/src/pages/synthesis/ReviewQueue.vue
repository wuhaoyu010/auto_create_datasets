<template>
  <div class="review-queue-page" v-loading="loading">
    <!-- 顶部栏 -->
    <header class="review-header">
      <el-button text :icon="ArrowLeft" @click="goBack" class="back-btn">返回</el-button>
      <div class="header-center">
        <h1 class="header-title">人工复核</h1>
        <span class="header-sub" v-if="totalAll > 0">
          已审核 <strong>{{ reviewedCount }}</strong> / {{ totalAll }}
        </span>
      </div>
      <div class="header-right">
        <el-button :icon="Refresh" @click="loadPending">刷新</el-button>
      </div>
    </header>

    <!-- 空状态 / 完成态 -->
    <div v-if="!loading && pendingItems.length === 0" class="empty-wrap">
      <div class="empty-state">
        <div class="empty-state__icon">
          <el-icon><CircleCheckFilled /></el-icon>
        </div>
        <div class="empty-state__title">
          {{ reviewedCount > 0 ? '全部审核完成' : '暂无待审核项目' }}
        </div>
        <div class="empty-state__description">
          <template v-if="reviewedCount > 0">
            共完成 {{ reviewedCount }} 项审核
          </template>
          <template v-else>
            当前作业没有待审核的合成结果
          </template>
        </div>

        <!-- 完成统计 -->
        <div v-if="reviewedCount > 0" class="review-stats">
          <div class="review-stats__item review-stats__item--success">
            <div class="review-stats__value">{{ approvedCount }}</div>
            <div class="review-stats__label">通过</div>
          </div>
          <div class="review-stats__item review-stats__item--danger">
            <div class="review-stats__value">{{ rejectedCount }}</div>
            <div class="review-stats__label">拒绝</div>
          </div>
        </div>

        <div class="empty-actions">
          <el-button type="primary" @click="goBack">返回作业详情</el-button>
        </div>
      </div>
    </div>

    <!-- 审核主区 -->
    <div v-else-if="currentItem" class="review-main">
      <div class="review-main__left">
        <!-- 图片预览 -->
        <div class="preview-panel">
          <div class="preview-panel__toolbar">
            <span class="preview-panel__title">图片预览</span>
            <span class="preview-panel__id" v-if="currentItemId">
              ID: {{ currentItemId }}
            </span>
            <el-button
              v-if="imageUrl"
              text
              size="small"
              :icon="ZoomIn"
              @click="showViewer = true"
            >放大</el-button>
          </div>

          <div class="image-stage" ref="stageRef">
            <div v-if="imageUrl" class="image-frame">
              <img
                :src="imageUrl"
                :key="imageUrl"
                class="image-frame__img"
                @load="onImageLoad"
                @error="onImageError"
                @click="showViewer = true"
              />
              <div
                v-for="(ann, idx) in currentAnnotations"
                :key="idx"
                class="annotation-box"
                :style="annotationStyle(ann)"
              >
                <span
                  class="annotation-box__label"
                  :style="{ backgroundColor: getClassColor(ann.class_name) }"
                >
                  {{ ann.class_name }}
                </span>
              </div>
            </div>
            <div v-else class="image-placeholder">
              <el-icon class="image-placeholder__icon"><Picture /></el-icon>
              <p class="image-placeholder__text">图片不存在</p>
              <p class="image-placeholder__path">{{ currentItem.image_path || '无路径' }}</p>
            </div>
          </div>

          <!-- 底部导航 -->
          <div class="preview-nav">
            <el-button
              :icon="ArrowLeft"
              :disabled="currentIndex === 0"
              @click="prevItem"
            >上一个</el-button>
            <span class="preview-nav__pos">
              {{ currentIndex + 1 }} / {{ pendingItems.length }}
            </span>
            <el-button
              :disabled="currentIndex >= pendingItems.length - 1"
              @click="nextItem"
            >下一个<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
          </div>
        </div>
      </div>

      <!-- 右侧审核面板 -->
      <div class="review-main__right">
        <div class="review-panel">
          <!-- 自动评分 + 自动问题 -->
          <section class="panel-section">
            <h3 class="panel-section__title">自动评估</h3>
            <div class="auto-meta">
              <div class="auto-meta__row">
                <span class="auto-meta__label">自动评分</span>
                <div class="auto-meta__value">
                  <template v-if="currentItem.auto_score != null">
                    <span
                      class="score-pill"
                      :class="scoreClass(currentItem.auto_score)"
                    >{{ currentItem.auto_score.toFixed(2) }}</span>
                  </template>
                  <span v-else class="text-muted">无</span>
                </div>
              </div>
              <div class="auto-meta__row">
                <span class="auto-meta__label">自动问题</span>
                <div class="auto-meta__value">
                  <template v-if="currentItem.auto_issues && currentItem.auto_issues.length">
                    <el-tag
                      v-for="issue in currentItem.auto_issues"
                      :key="issue"
                      type="warning"
                      size="small"
                      class="issue-tag"
                    >{{ issue }}</el-tag>
                  </template>
                  <span v-else class="text-muted">无</span>
                </div>
              </div>
            </div>
          </section>

          <!-- 标注列表 -->
          <section class="panel-section">
            <h3 class="panel-section__title">
              标注列表
              <span class="panel-section__count">{{ currentAnnotations.length }}</span>
            </h3>
            <div v-if="currentAnnotations.length === 0" class="text-muted panel-empty">
              暂无标注信息
            </div>
            <ul v-else class="annotation-list">
              <li
                v-for="(ann, idx) in currentAnnotations"
                :key="idx"
                class="annotation-list__item"
              >
                <span
                  class="annotation-list__dot"
                  :style="{ backgroundColor: getClassColor(ann.class_name) }"
                ></span>
                <span class="annotation-list__name">{{ ann.class_name }}</span>
                <span class="annotation-list__bbox" v-if="ann.bbox">
                  ({{ ann.bbox[0] }}, {{ ann.bbox[1] }}) ·
                  {{ ann.bbox[2] - ann.bbox[0] }} × {{ ann.bbox[3] - ann.bbox[1] }}
                </span>
              </li>
            </ul>
          </section>

          <!-- 审核表单 -->
          <section class="panel-section">
            <h3 class="panel-section__title">审核信息</h3>
            <el-form label-position="top" class="review-form">
              <el-form-item label="审核人">
                <el-input
                  v-model="reviewer"
                  placeholder="请输入审核人姓名"
                  clearable
                />
              </el-form-item>
              <el-form-item label="备注">
                <el-input
                  v-model="comment"
                  type="textarea"
                  :rows="3"
                  placeholder="审核备注（可选）"
                  resize="none"
                />
              </el-form-item>
            </el-form>

            <div class="review-actions">
              <el-button
                type="success"
                size="large"
                :loading="approving"
                :icon="Select"
                @click="handleApprove"
              >通过 <kbd>A</kbd></el-button>
              <el-button
                type="danger"
                size="large"
                :loading="rejecting"
                :icon="CloseBold"
                @click="handleReject"
              >拒绝 <kbd>R</kbd></el-button>
            </div>
          </section>

          <!-- 快捷键提示 -->
          <div class="shortcut-hint">
            <span class="shortcut-hint__item"><kbd>A</kbd> 通过</span>
            <span class="shortcut-hint__item"><kbd>R</kbd> 拒绝</span>
            <span class="shortcut-hint__item"><kbd>←</kbd>/<kbd>→</kbd> 切换</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 底部进度条 -->
    <footer v-if="totalAll > 0" class="review-progress">
      <el-progress
        :percentage="reviewedPercent"
        :stroke-width="10"
        :show-text="false"
        :color="progressColor"
      />
      <div class="review-progress__text">
        <span>审核进度</span>
        <strong>{{ reviewedCount }} / {{ totalAll }}</strong>
      </div>
    </footer>

    <!-- 图片放大查看器 -->
    <el-image-viewer
      v-if="showViewer && imageUrl"
      :url-list="viewerUrlList"
      :z-index="3000"
      @close="showViewer = false"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft,
  ArrowRight,
  Refresh,
  Picture,
  Select,
  ZoomIn,
  CircleCheckFilled,
  CloseBold,
} from '@element-plus/icons-vue'
import { synthesisAPI } from '@/services/api'
import type { ReviewItem, Annotation } from '@/types/synthesis'

const route = useRoute()
const router = useRouter()
const jobId = route.params.jobId as string

const loading = ref(false)
const pendingItems = ref<ReviewItem[]>([])
const currentIndex = ref(0)

const reviewer = ref('')
const comment = ref('')
const approving = ref(false)
const rejecting = ref(false)

// 图片尺寸（用于标注框百分比定位）
const naturalWidth = ref(0)
const naturalHeight = ref(0)
const imageError = ref(false)
const showViewer = ref(false)

// 统计
const approvedCount = ref(0)
const rejectedCount = ref(0)
// 初始待审核总数（用于进度统计，不随审核减少）
const totalAll = ref(0)

const currentItem = computed<ReviewItem | null>(() =>
  pendingItems.value[currentIndex.value] || null
)

const currentItemId = computed(() =>
  currentItem.value?.item_id || (currentItem.value as any)?.id || ''
)

const imageUrl = computed(() => {
  const item = currentItem.value as any
  if (!item) return ''
  return item.image_path || item.result_url || item.image_url || item.file_url || ''
})

const viewerUrlList = computed(() => (imageUrl.value ? [imageUrl.value] : []))

const currentAnnotations = computed<Annotation[]>(() => {
  const item = currentItem.value as any
  const anns = item?.annotations || item?.labels || item?.result?.annotations
  return Array.isArray(anns) ? anns : []
})

const reviewedCount = computed(() => approvedCount.value + rejectedCount.value)

const reviewedPercent = computed(() => {
  if (totalAll.value === 0) return 0
  return Math.round((reviewedCount.value / totalAll.value) * 100)
})

const progressColor = computed(() => {
  if (reviewedPercent.value >= 100) return '#10B981'
  return '#4F46E5'
})

// 预定义调色板，给类别分配稳定颜色
const PALETTE = [
  '#EF4444', '#F59E0B', '#10B981', '#3B82F6',
  '#8B5CF6', '#EC4899', '#14B8A6', '#F97316',
  '#6366F1', '#84CC16',
]

const colorCache = new Map<string, string>()
let colorCursor = 0

const getClassColor = (className: string): string => {
  if (!className) return PALETTE[0]
  if (colorCache.has(className)) return colorCache.get(className)!
  const color = PALETTE[colorCursor % PALETTE.length]
  colorCursor++
  colorCache.set(className, color)
  return color
}

const scoreClass = (score: number): string => {
  if (score >= 0.8) return 'score-pill--success'
  if (score >= 0.5) return 'score-pill--warning'
  return 'score-pill--danger'
}

const annotationStyle = (ann: Annotation) => {
  if (!ann.bbox || naturalWidth.value === 0 || naturalHeight.value === 0) {
    return { display: 'none' }
  }
  const [x1, y1, x2, y2] = ann.bbox
  const color = getClassColor(ann.class_name)
  return {
    left: `${(x1 / naturalWidth.value) * 100}%`,
    top: `${(y1 / naturalHeight.value) * 100}%`,
    width: `${((x2 - x1) / naturalWidth.value) * 100}%`,
    height: `${((y2 - y1) / naturalHeight.value) * 100}%`,
    borderColor: color,
    boxShadow: `0 0 0 1px ${color}33`,
  } as Record<string, string>
}

const onImageLoad = (e: Event) => {
  const img = e.target as HTMLImageElement
  naturalWidth.value = img.naturalWidth
  naturalHeight.value = img.naturalHeight
  imageError.value = false
}

const onImageError = () => {
  imageError.value = true
  naturalWidth.value = 0
  naturalHeight.value = 0
}

const loadPending = async () => {
  loading.value = true
  try {
    const res: any = await synthesisAPI.review.listPending(jobId)
    const data = res?.data ?? res
    const list = Array.isArray(data) ? data : (data?.items ?? [])
    pendingItems.value = list as ReviewItem[]
    if (totalAll.value === 0 || list.length > totalAll.value) {
      totalAll.value = list.length
    }
    if (currentIndex.value >= pendingItems.value.length) {
      currentIndex.value = 0
    }
    resetImageMeta()
  } catch (error: any) {
    ElMessage.error('加载待审核项目失败：' + (error?.message || '未知错误'))
  } finally {
    loading.value = false
  }
}

const resetImageMeta = () => {
  naturalWidth.value = 0
  naturalHeight.value = 0
  imageError.value = false
}

const handleApprove = async () => {
  if (!currentItem.value) return
  approving.value = true
  try {
    await synthesisAPI.review.approve(currentItemId.value, {
      reviewer: reviewer.value || undefined,
      comment: comment.value || undefined,
    })
    ElMessage.success('已通过审核')
    approvedCount.value++
    removeFromQueue()
  } catch (error: any) {
    ElMessage.error('审核操作失败：' + (error?.message || '未知错误'))
  } finally {
    approving.value = false
  }
}

const handleReject = async () => {
  if (!currentItem.value) return
  rejecting.value = true
  try {
    await synthesisAPI.review.reject(currentItemId.value, {
      reviewer: reviewer.value || undefined,
      comment: comment.value || undefined,
    })
    ElMessage.success('已拒绝')
    rejectedCount.value++
    removeFromQueue()
  } catch (error: any) {
    ElMessage.error('审核操作失败：' + (error?.message || '未知错误'))
  } finally {
    rejecting.value = false
  }
}

const removeFromQueue = () => {
  pendingItems.value.splice(currentIndex.value, 1)
  comment.value = ''
  if (currentIndex.value >= pendingItems.value.length) {
    currentIndex.value = Math.max(0, pendingItems.value.length - 1)
  }
  resetImageMeta()
}

const prevItem = () => {
  if (currentIndex.value > 0) {
    currentIndex.value--
    comment.value = ''
    resetImageMeta()
  }
}

const nextItem = () => {
  if (currentIndex.value < pendingItems.value.length - 1) {
    currentIndex.value++
    comment.value = ''
    resetImageMeta()
  }
}

const onKeydown = (e: KeyboardEvent) => {
  // 忽略输入框中的按键
  const target = e.target as HTMLElement
  if (target) {
    const tag = target.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || target.isContentEditable) {
      return
    }
  }
  // 完成态或空状态下不响应快捷键
  if (pendingItems.value.length === 0) return

  const key = e.key.toLowerCase()
  if (key === 'a') {
    e.preventDefault()
    if (!approving.value && !rejecting.value) handleApprove()
  } else if (key === 'r') {
    e.preventDefault()
    if (!approving.value && !rejecting.value) handleReject()
  } else if (e.key === 'ArrowLeft') {
    e.preventDefault()
    prevItem()
  } else if (e.key === 'ArrowRight') {
    e.preventDefault()
    nextItem()
  }
}

const goBack = () => {
  router.push(`/synthesis/jobs/${jobId}`)
}

onMounted(async () => {
  document.addEventListener('keydown', onKeydown)
  await loadPending()
  // 确保首屏图片元数据刷新
  await nextTick()
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.review-queue-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: calc(100vh - var(--header-height));
  padding: var(--space-lg) var(--space-xl) var(--space-lg);
  max-width: var(--content-max-width);
  margin: 0 auto;
  box-sizing: border-box;
}

/* === 顶部栏 === */
.review-header {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding-bottom: var(--space-md);
  border-bottom: 1px solid var(--color-border);
  margin-bottom: var(--space-lg);
}

.back-btn {
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
}

.header-center {
  flex: 1;
  display: flex;
  align-items: baseline;
  gap: var(--space-md);
}

.header-title {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  margin: 0;
}

.header-sub {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.header-sub strong {
  color: var(--color-primary);
  font-weight: var(--font-weight-semibold);
}

/* === 空状态 === */
.empty-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-state {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-xl);
  padding: var(--space-3xl) var(--space-2xl);
  text-align: center;
  max-width: 480px;
  width: 100%;
  box-shadow: var(--shadow-sm);
}

.empty-state__icon {
  font-size: 56px;
  color: var(--color-success);
  margin-bottom: var(--space-lg);
}

.empty-state__title {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-sm);
}

.empty-state__description {
  font-size: var(--font-size-base);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-xl);
}

.review-stats {
  display: flex;
  justify-content: center;
  gap: var(--space-2xl);
  margin-bottom: var(--space-xl);
}

.review-stats__item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--space-lg) var(--space-2xl);
  border-radius: var(--radius-lg);
  min-width: 120px;
}

.review-stats__item--success {
  background: var(--color-success-bg);
}

.review-stats__item--danger {
  background: var(--color-danger-bg);
}

.review-stats__value {
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  line-height: 1.2;
}

.review-stats__item--success .review-stats__value {
  color: var(--color-success);
}

.review-stats__item--danger .review-stats__value {
  color: var(--color-danger);
}

.review-stats__label {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  margin-top: var(--space-xs);
}

.empty-actions {
  display: flex;
  justify-content: center;
  gap: var(--space-md);
}

/* === 主区 === */
.review-main {
  flex: 1;
  display: flex;
  gap: var(--space-lg);
  min-height: 0;
}

.review-main__left {
  flex: 0 0 60%;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.review-main__right {
  flex: 0 0 calc(40% - var(--space-lg));
  display: flex;
  flex-direction: column;
  min-width: 0;
}

/* === 预览面板 === */
.preview-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
  overflow: hidden;
  min-height: 0;
}

.preview-panel__toolbar {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  border-bottom: 1px solid var(--color-border-light);
  background: var(--color-bg-alt);
}

.preview-panel__title {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.preview-panel__id {
  flex: 1;
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-stage {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-lg);
  background:
    linear-gradient(45deg, #f1f5f9 25%, transparent 25%),
    linear-gradient(-45deg, #f1f5f9 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, #f1f5f9 75%),
    linear-gradient(-45deg, transparent 75%, #f1f5f9 75%);
  background-size: 20px 20px;
  background-position: 0 0, 0 10px, 10px -10px, -10px 0px;
  background-color: var(--color-surface);
  overflow: hidden;
  min-height: 320px;
}

.image-frame {
  position: relative;
  display: inline-block;
  max-width: 100%;
  max-height: 100%;
  cursor: zoom-in;
}

.image-frame__img {
  display: block;
  max-width: 100%;
  max-height: calc(100vh - 320px);
  width: auto;
  height: auto;
  user-select: none;
  -webkit-user-drag: none;
}

.annotation-box {
  position: absolute;
  border: 2px solid;
  border-radius: 2px;
  box-sizing: border-box;
  pointer-events: none;
}

.annotation-box__label {
  position: absolute;
  top: -22px;
  left: -2px;
  padding: 1px 6px;
  font-size: 11px;
  font-weight: var(--font-weight-semibold);
  color: #fff;
  border-radius: var(--radius-sm);
  white-space: nowrap;
  line-height: 1.4;
}

.image-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--color-text-tertiary);
  text-align: center;
  padding: var(--space-2xl);
}

.image-placeholder__icon {
  font-size: 56px;
  margin-bottom: var(--space-md);
  color: var(--color-text-disabled);
}

.image-placeholder__text {
  font-size: var(--font-size-base);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-xs);
}

.image-placeholder__path {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
  word-break: break-all;
  max-width: 400px;
}

/* === 预览底部导航 === */
.preview-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-md) var(--space-lg);
  border-top: 1px solid var(--color-border-light);
  background: var(--color-bg-alt);
}

.preview-nav__pos {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-weight: var(--font-weight-medium);
}

/* === 右侧审核面板 === */
.review-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
  overflow-y: auto;
}

.panel-section {
  padding: var(--space-lg);
  border-bottom: 1px solid var(--color-border-light);
}

.panel-section:last-of-type {
  border-bottom: none;
}

.panel-section__title {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0 0 var(--space-md);
}

.panel-section__count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
  background: var(--color-bg-alt);
  border-radius: var(--radius-full);
}

.panel-empty {
  padding: var(--space-sm) 0;
  font-size: var(--font-size-sm);
}

/* 自动评估 */
.auto-meta {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.auto-meta__row {
  display: flex;
  align-items: flex-start;
  gap: var(--space-md);
}

.auto-meta__label {
  flex: 0 0 72px;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  line-height: 24px;
}

.auto-meta__value {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
  align-items: center;
  min-height: 24px;
}

.score-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 10px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  font-family: var(--font-mono);
  border-radius: var(--radius-full);
}

.score-pill--success {
  background: var(--color-success-bg);
  color: var(--color-success);
}

.score-pill--warning {
  background: var(--color-warning-bg);
  color: var(--color-warning);
}

.score-pill--danger {
  background: var(--color-danger-bg);
  color: var(--color-danger);
}

.issue-tag {
  margin: 0;
}

/* 标注列表 */
.annotation-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.annotation-list__item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  background: var(--color-bg-alt);
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
}

.annotation-list__dot {
  flex: 0 0 10px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.annotation-list__name {
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.annotation-list__bbox {
  margin-left: auto;
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
}

/* 审核表单 */
.review-form {
  margin: 0;
}

.review-form :deep(.el-form-item) {
  margin-bottom: var(--space-md);
}

.review-form :deep(.el-form-item__label) {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-medium);
  padding-bottom: var(--space-xs);
  line-height: 1.4;
}

.review-actions {
  display: flex;
  gap: var(--space-md);
  margin-top: var(--space-md);
}

.review-actions .el-button {
  flex: 1;
}

.review-actions kbd,
.shortcut-hint kbd {
  display: inline-block;
  padding: 0 5px;
  margin-left: 4px;
  font-size: 11px;
  font-family: var(--font-mono);
  line-height: 16px;
  background: rgba(255, 255, 255, 0.25);
  border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: var(--radius-sm);
}

/* 快捷键提示 */
.shortcut-hint {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  background: var(--color-bg-alt);
  border-top: 1px solid var(--color-border-light);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.shortcut-hint__item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.shortcut-hint kbd {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
}

.text-muted {
  color: var(--color-text-tertiary);
  font-size: var(--font-size-sm);
}

/* === 底部进度条 === */
.review-progress {
  margin-top: var(--space-lg);
  padding-top: var(--space-md);
  border-top: 1px solid var(--color-border);
}

.review-progress__text {
  display: flex;
  justify-content: space-between;
  margin-top: var(--space-sm);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.review-progress__text strong {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
}

/* === 响应式 === */
@media (max-width: 1100px) {
  .review-main {
    flex-direction: column;
  }

  .review-main__left,
  .review-main__right {
    flex: 1 1 auto;
    width: 100%;
  }

  .image-frame__img {
    max-height: 50vh;
  }
}
</style>
