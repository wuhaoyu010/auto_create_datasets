<template>
  <div class="page-container review-queue-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <h1 class="page-title">人工复核队列</h1>
        <p class="page-subtitle">
          查看AI自动审核结果，对合成数据进行人工复核与确认
        </p>
      </div>
      <div class="page-header__right">
        <span
          v-if="reviewTasks.length > 0"
          class="status-badge status-badge--warning"
        >
          <span class="status-badge__dot"></span>
          待审核 {{ reviewTasks.length }} 项
        </span>
        <el-button :loading="loading" @click="handleRefresh">
          <el-icon><Refresh /></el-icon>
          <span>刷新队列</span>
        </el-button>
      </div>
    </div>

    <!-- 流程引导提示 -->
    <el-alert
      class="quick-test-banner"
      type="info"
      :closable="false"
      show-icon
    >
      <template #title>
        <span>此为<strong>单张快速验证</strong>的复核队列。批量作业的审核请前往</span>
        <router-link to="/synthesis/review-list" class="banner-link">审核队列</router-link>
        <span>。</span>
      </template>
    </el-alert>

    <!-- 顶部统计卡片 -->
    <div v-if="!loading && reviewTasks.length > 0" class="stat-cards">
      <div class="stat-card">
        <span class="stat-card__label">待审核任务</span>
        <span class="stat-card__value">{{ reviewTasks.length }}</span>
      </div>
      <div class="stat-card">
        <span class="stat-card__label">平均评分</span>
        <span class="stat-card__value">{{ averageScore }}<span class="stat-card__unit">分</span></span>
      </div>
      <div class="stat-card">
        <span class="stat-card__label">高分任务</span>
        <span class="stat-card__value">{{ highScoreCount }}<span class="stat-card__unit">项</span></span>
      </div>
      <div class="stat-card">
        <span class="stat-card__label">需关注任务</span>
        <span class="stat-card__value">{{ lowScoreCount }}<span class="stat-card__unit">项</span></span>
      </div>
    </div>

    <!-- 骨架屏 -->
    <div v-if="loading" class="review-skeleton">
      <div v-for="i in 2" :key="`sk-${i}`" class="skeleton-card skeleton-card--review">
        <el-skeleton :rows="6" animated>
          <template #template>
            <el-skeleton-item variant="h3" style="width: 40%" />
            <el-skeleton-item variant="text" style="margin-top: 16px; width: 60%" />
            <el-skeleton-item variant="text" style="margin-top: 12px; width: 80%" />
            <el-skeleton-item variant="text" style="margin-top: 20px; width: 100%" />
            <el-skeleton-item variant="text" style="margin-top: 12px; width: 100%" />
          </template>
        </el-skeleton>
      </div>
    </div>

    <!-- 复核列表 -->
    <div v-else-if="reviewTasks.length > 0" class="review-list">
      <el-card
        v-for="review in reviewTasks"
        :key="review.task_id"
        class="review-card"
      >
        <div class="review-card__body">
          <!-- 左侧：任务信息 + 合成图预览 -->
          <div class="review-card__left">
            <div class="task-meta">
              <div class="task-meta__row">
                <span class="task-meta__label">任务ID</span>
                <span class="task-meta__value">{{ review.task_id }}</span>
              </div>
              <div class="task-meta__row">
                <span class="task-meta__label">模板</span>
                <span class="task-meta__value">{{ review.task.template_name }}</span>
              </div>
              <div class="task-meta__row">
                <span class="task-meta__label">创建时间</span>
                <span class="task-meta__value">{{ formatDate(review.task.created_at) }}</span>
              </div>
            </div>
            <div class="preview-thumbnails">
              <span class="preview-thumbnails__label">合成图预览</span>
              <div class="preview-thumbnails__grid">
                <el-image
                  v-for="(url, index) in (review.task.synthetic_image_urls || []).slice(0, 4)"
                  :key="index"
                  :src="url"
                  :preview-src-list="review.task.synthetic_image_urls"
                  fit="cover"
                  class="thumbnail"
                >
                  <template #error>
                    <div class="image-placeholder">
                      <el-icon><Picture /></el-icon>
                    </div>
                  </template>
                </el-image>
                <div
                  v-if="!review.task.synthetic_image_urls?.length"
                  class="image-placeholder image-placeholder--inline"
                >
                  <el-icon><Picture /></el-icon>
                  <span>暂无预览</span>
                </div>
              </div>
            </div>
          </div>

          <!-- 中间：审核评分 + 问题列表 -->
          <div class="review-card__center">
            <div class="score-block">
              <span class="score-block__value">{{ review.review_result.score }}</span>
              <span class="score-block__unit">分</span>
            </div>
            <span
              class="status-badge"
              :class="getScoreBadgeClass(review.review_result.score)"
            >
              <span class="status-badge__dot"></span>
              {{ getScoreLevelText(review.review_result.score) }}
            </span>
            <div v-if="review.review_result.issues.length > 0" class="review-issues">
              <span class="review-issues__title">审核问题</span>
              <ul class="review-issues__list">
                <li v-for="issue in review.review_result.issues" :key="issue">
                  {{ issue }}
                </li>
              </ul>
            </div>
            <div v-else class="review-issues review-issues--empty">
              <span class="review-issues__title">审核问题</span>
              <span class="review-issues__placeholder">未发现明显问题</span>
            </div>
          </div>

          <!-- 右侧：操作按钮 -->
          <div class="review-card__right">
            <el-button
              type="success"
              @click="handleApprove(review.task_id)"
              :loading="approvingIds.includes(review.task_id)"
              class="action-btn"
            >
              <el-icon><Check /></el-icon>
              <span>通过审核</span>
            </el-button>
            <el-button
              type="danger"
              plain
              @click="handleReject(review.task_id)"
              :loading="rejectingIds.includes(review.task_id)"
              class="action-btn"
            >
              <el-icon><Close /></el-icon>
              <span>拒绝审核</span>
            </el-button>
            <el-button
              @click="handleViewDetail(review.task_id)"
              class="action-btn"
            >
              <el-icon><View /></el-icon>
              <span>查看详情</span>
            </el-button>
          </div>
        </div>
      </el-card>
    </div>

    <!-- 空状态 -->
    <div v-else class="empty-state empty-state--card">
      <el-icon class="empty-state__icon"><BellFilled /></el-icon>
      <div class="empty-state__title">当前没有待审核任务</div>
      <div class="empty-state__description">
        所有任务已审核完成，点击刷新队列查看是否有新任务
      </div>
      <el-button type="primary" @click="handleRefresh">
        <el-icon><Refresh /></el-icon>
        刷新队列
      </el-button>
    </div>

    <!-- 拒绝原因对话框 -->
    <el-dialog
      v-model="showRejectDialog"
      title="拒绝审核"
      width="500px"
    >
      <el-form :model="rejectForm" label-position="top">
        <el-form-item label="拒绝原因">
          <el-input
            v-model="rejectForm.reason"
            type="textarea"
            :rows="5"
            placeholder="请输入拒绝原因（必填）"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showRejectDialog = false">取消</el-button>
        <el-button
          type="danger"
          @click="handleRejectConfirm"
          :loading="rejecting"
        >
          确认拒绝
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  Refresh,
  Check,
  Close,
  View,
  Picture,
  BellFilled,
} from '@element-plus/icons-vue'
import type { ReviewTask } from '@/types'
import { useReviewStore } from '@/stores'
import { wsClient } from '@/services/websocket'
import { useApi } from '@/composables/useApi'

const router = useRouter()
const reviewStore = useReviewStore()
const { call, confirm } = useApi()

const loading = ref(false)
const reviewTasks = computed(() => reviewStore.reviewTasks)
const approvingIds = ref<string[]>([])
const rejectingIds = ref<string[]>([])
const showRejectDialog = ref(false)
const rejecting = ref(false)
const currentRejectTaskId = ref('')
const rejectForm = ref({
  reason: ''
})

// 统计数据
const averageScore = computed(() => {
  if (reviewTasks.value.length === 0) return '0'
  const sum = reviewTasks.value.reduce((acc, r) => acc + r.review_result.score, 0)
  return (sum / reviewTasks.value.length).toFixed(1)
})

const highScoreCount = computed(() => {
  return reviewTasks.value.filter(r => r.review_result.score >= 80).length
})

const lowScoreCount = computed(() => {
  return reviewTasks.value.filter(r => r.review_result.score < 60).length
})

// WebSocket订阅取消函数
let unsubscribe: (() => void) | null = null

const getScoreBadgeClass = (score: number) => {
  if (score >= 80) return 'status-badge--success'
  if (score >= 60) return 'status-badge--warning'
  return 'status-badge--danger'
}

const getScoreLevelText = (score: number) => {
  if (score >= 80) return '优秀'
  if (score >= 60) return '合格'
  return '不合格'
}

const formatDate = (date: string) => {
  return new Date(date).toLocaleString('zh-CN')
}

const handleApprove = async (taskId: string) => {
  const ok = await confirm('确认通过该任务的审核？', '通过审核', 'warning')
  if (!ok) return
  approvingIds.value.push(taskId)
  const result = await call(
    () => reviewStore.approveReview(taskId),
    { successMsg: '审核通过' }
  )
  approvingIds.value = approvingIds.value.filter(id => id !== taskId)
  if (result === null) {
    // 错误已在 call 中处理
  }
}

const handleReject = (taskId: string) => {
  currentRejectTaskId.value = taskId
  rejectForm.value.reason = ''
  showRejectDialog.value = true
}

const handleRejectConfirm = async () => {
  if (!rejectForm.value.reason.trim()) {
    ElMessage.warning('请输入拒绝原因')
    return
  }

  rejectingIds.value.push(currentRejectTaskId.value)
  rejecting.value = true

  const result = await call(
    () => reviewStore.rejectReview(currentRejectTaskId.value, rejectForm.value.reason),
    { successMsg: '审核已拒绝' }
  )

  rejectingIds.value = rejectingIds.value.filter(id => id !== currentRejectTaskId.value)
  rejecting.value = false

  if (result !== null) {
    showRejectDialog.value = false
  }
}

const handleViewDetail = (taskId: string) => {
  router.push(`/tasks/${taskId}`)
}

const handleRefresh = async () => {
  loading.value = true
  await call(
    () => reviewStore.fetchPendingReviews(),
    { successMsg: '队列已刷新', showError: false }
  )
  loading.value = false
}

// WebSocket订阅复核通知
const subscribeToReviewNotifications = async () => {
  try {
    await wsClient.connect()
    unsubscribe = wsClient.subscribeReviewNotifications((review: ReviewTask) => {
      reviewStore.addReviewTask(review)
      ElMessage.warning('有新任务需要审核')
    })
  } catch (error) {
    console.error('WebSocket连接失败:', error)
  }
}

// 生命周期
onMounted(async () => {
  loading.value = true
  await call(
    () => reviewStore.fetchPendingReviews(),
    { showError: false }
  )
  loading.value = false

  // 订阅复核通知
  subscribeToReviewNotifications()
})

onUnmounted(() => {
  if (unsubscribe) {
    unsubscribe()
  }
})
</script>

<style scoped lang="scss">
.review-queue-page {
  padding: var(--space-xl);
  max-width: var(--content-max-width);
  margin: 0 auto;

  .quick-test-banner {
    margin-bottom: var(--space-lg);
    border-radius: var(--radius-lg);
  }

  .banner-link {
    color: var(--color-primary);
    font-weight: var(--font-weight-semibold);
    margin: 0 4px;
    text-decoration: none;
    &:hover { text-decoration: underline; }
  }
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: var(--space-xl);
  gap: var(--space-lg);
}

.page-header__left {
  flex: 1;
  min-width: 0;
}

.page-header__right {
  display: flex;
  align-items: center;
  gap: var(--space-md);
}

/* 统计卡片 */
.stat-cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-lg);
  margin-bottom: var(--space-xl);
}

.stat-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-lg) var(--space-xl);
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  box-shadow: var(--shadow-xs);
  transition: box-shadow var(--transition-base);
}

.stat-card:hover {
  box-shadow: var(--shadow-sm);
}

.stat-card__label {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  font-weight: var(--font-weight-medium);
}

.stat-card__value {
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  line-height: 1.2;
}

.stat-card__unit {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-tertiary);
  margin-left: var(--space-xs);
}

/* 骨架屏 */
.review-skeleton {
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
}

.skeleton-card--review {
  padding: var(--space-xl);
}

/* 复核列表 */
.review-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
}

.review-card {
  border-radius: var(--radius-lg);
  transition: box-shadow var(--transition-base);
}

.review-card:hover {
  box-shadow: var(--shadow-md);
}

.review-card__body {
  display: grid;
  grid-template-columns: 2fr 1fr auto;
  gap: var(--space-xl);
  align-items: stretch;
}

/* 左侧：任务信息 + 预览 */
.review-card__left {
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
  min-width: 0;
}

.task-meta {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.task-meta__row {
  display: flex;
  align-items: center;
  gap: var(--space-md);
}

.task-meta__label {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  min-width: 64px;
  font-weight: var(--font-weight-medium);
}

.task-meta__value {
  font-size: var(--font-size-sm);
  color: var(--color-text-primary);
  font-weight: var(--font-weight-medium);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.preview-thumbnails {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.preview-thumbnails__label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  font-weight: var(--font-weight-medium);
}

.preview-thumbnails__grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-sm);
}

.thumbnail {
  width: 100%;
  aspect-ratio: 1;
  border-radius: var(--radius-md);
  background-color: var(--color-bg-alt);
  border: 1px solid var(--color-border-light);
}

.image-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-tertiary);
  font-size: 24px;
  width: 100%;
  height: 100%;
}

.image-placeholder--inline {
  flex-direction: row;
  gap: var(--space-sm);
  font-size: var(--font-size-xs);
  grid-column: 1 / -1;
  padding: var(--space-lg);
  border-radius: var(--radius-md);
  background-color: var(--color-bg-alt);
}

.image-placeholder--inline span {
  font-size: var(--font-size-xs);
}

/* 中间：评分 + 问题 */
.review-card__center {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-md);
  padding: var(--space-sm) 0;
  border-left: 1px solid var(--color-border-light);
  padding-left: var(--space-xl);
}

.score-block {
  display: flex;
  align-items: baseline;
  gap: var(--space-xs);
}

.score-block__value {
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-primary);
  line-height: 1;
}

.score-block__unit {
  font-size: var(--font-size-base);
  color: var(--color-text-tertiary);
  font-weight: var(--font-weight-medium);
}

.review-issues {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  width: 100%;
}

.review-issues__title {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-semibold);
}

.review-issues__list {
  margin: 0;
  padding-left: var(--space-lg);
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
}

.review-issues__list li {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  line-height: 1.5;
}

.review-issues__placeholder {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  font-style: italic;
}

/* 右侧：操作按钮 */
.review-card__right {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  justify-content: center;
  min-width: 140px;
}

.action-btn {
  width: 100%;
}

/* 空状态 */
.empty-state--card {
  background-color: var(--color-surface);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-3xl) var(--space-xl);
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
    align-items: stretch;
  }

  .page-header__right {
    justify-content: flex-start;
    flex-wrap: wrap;
  }

  .stat-cards {
    grid-template-columns: repeat(2, 1fr);
  }

  .review-card__body {
    grid-template-columns: 1fr;
    gap: var(--space-lg);
  }

  .review-card__center {
    border-left: none;
    border-top: 1px solid var(--color-border-light);
    padding-left: 0;
    padding-top: var(--space-lg);
  }

  .review-card__right {
    flex-direction: row;
    flex-wrap: wrap;
  }

  .action-btn {
    flex: 1;
    min-width: 120px;
  }

  .preview-thumbnails__grid {
    grid-template-columns: repeat(3, 1fr);
  }
}
</style>
