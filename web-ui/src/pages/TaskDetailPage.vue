<template>
  <div class="page-container task-detail-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <div class="page-header__title-row">
          <el-button text class="back-btn" @click="handleBack">
            <el-icon><ArrowLeft /></el-icon>
          </el-button>
          <h1 class="page-title">任务详情</h1>
          <span
            v-if="task"
            class="status-badge"
            :class="getStatusBadgeClass(task.status)"
          >
            <span class="status-badge__dot"></span>
            {{ getStatusText(task.status) }}
          </span>
        </div>
        <p class="page-subtitle">任务ID：{{ task?.id || '-' }}</p>
      </div>
      <div class="page-header__right">
        <el-button @click="handleBack">
          <el-icon><Back /></el-icon>
          <span>返回列表</span>
        </el-button>
      </div>
    </div>

    <!-- 骨架屏 -->
    <div v-if="loading" class="detail-skeleton">
      <div class="stat-cards">
        <div v-for="i in 4" :key="`stat-sk-${i}`" class="skeleton-card stat-card">
          <el-skeleton :rows="2" animated />
        </div>
      </div>
      <div class="skeleton-card section-skeleton">
        <el-skeleton :rows="6" animated />
      </div>
      <div class="skeleton-card section-skeleton">
        <el-skeleton :rows="4" animated />
      </div>
    </div>

    <!-- 内容区 -->
    <div v-else-if="task" class="detail-content">
      <!-- 顶部统计卡片 -->
      <div class="stat-cards">
        <div class="stat-card">
          <span class="stat-card__label">任务状态</span>
          <span class="stat-card__value">{{ getStatusText(task.status) }}</span>
        </div>
        <div class="stat-card">
          <span class="stat-card__label">进度百分比</span>
          <span class="stat-card__value">{{ taskProgress?.progress_percentage || 0 }}%</span>
        </div>
        <div class="stat-card">
          <span class="stat-card__label">创建时间</span>
          <span class="stat-card__value stat-card__value--sm">{{ formatDate(task.created_at) }}</span>
        </div>
        <div class="stat-card">
          <span class="stat-card__label">更新时间</span>
          <span class="stat-card__value stat-card__value--sm">{{ formatDate(task.updated_at) }}</span>
        </div>
      </div>

      <!-- 任务信息 -->
      <el-card class="section-card">
        <template #header>
          <div class="section-card__title">
            <el-icon><InfoFilled /></el-icon>
            <span>任务信息</span>
          </div>
        </template>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="任务ID">{{ task.id }}</el-descriptions-item>
          <el-descriptions-item label="模板名称">{{ task.template_name }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <span
              class="status-badge"
              :class="getStatusBadgeClass(task.status)"
            >
              <span class="status-badge__dot"></span>
              {{ getStatusText(task.status) }}
            </span>
          </el-descriptions-item>
          <el-descriptions-item label="进度">
            <el-progress
              :percentage="taskProgress?.progress_percentage || 0"
              :status="getProgressStatus(task.status)"
            />
          </el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatDate(task.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatDate(task.updated_at) }}</el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- 节点执行状态 -->
      <el-card v-if="taskProgress?.nodes?.length" class="section-card">
        <template #header>
          <div class="section-card__title">
            <el-icon><Operation /></el-icon>
            <span>节点执行状态</span>
          </div>
        </template>
        <el-timeline class="nodes-timeline">
          <el-timeline-item
            v-for="node in taskProgress.nodes"
            :key="node.id"
            :timestamp="formatDate(node.started_at)"
            :type="getNodeTimelineType(node.status)"
            :icon="getNodeIcon(node.status)"
            placement="top"
          >
            <div class="node-card">
              <div class="node-card__header">
                <span class="node-card__name">{{ node.name }}</span>
                <span
                  class="status-badge"
                  :class="getNodeBadgeClass(node.status)"
                >
                  <span class="status-badge__dot"></span>
                  {{ getNodeStatusText(node.status) }}
                </span>
              </div>
              <div v-if="node.duration" class="node-card__duration">
                <el-icon><Timer /></el-icon>
                <span>执行时间：{{ formatDuration(node.duration) }}</span>
              </div>
              <el-alert
                v-if="node.error"
                title="错误信息"
                type="error"
                :description="node.error"
                :closable="false"
                show-icon
                class="node-card__error"
              />
              <el-collapse v-if="node.output" class="node-card__output">
                <el-collapse-item title="输出详情">
                  <pre>{{ JSON.stringify(node.output, null, 2) }}</pre>
                </el-collapse-item>
              </el-collapse>
            </div>
          </el-timeline-item>
        </el-timeline>
      </el-card>

      <!-- 素材信息 -->
      <el-card class="section-card">
        <template #header>
          <div class="section-card__title">
            <el-icon><Picture /></el-icon>
            <span>素材信息</span>
          </div>
        </template>
        <div class="assets-grid">
          <div class="asset-group">
            <h4 class="asset-group__title">背景图片</h4>
            <el-image
              :src="task.background_url"
              fit="contain"
              class="background-image"
            >
              <template #error>
                <div class="image-placeholder">
                  <el-icon><Picture /></el-icon>
                  <span>暂无图片</span>
                </div>
              </template>
            </el-image>
          </div>
          <div class="asset-group">
            <h4 class="asset-group__title">对象图片</h4>
            <div class="object-images">
              <el-image
                v-for="(url, index) in task.object_urls"
                :key="index"
                :src="url"
                :preview-src-list="task.object_urls"
                fit="contain"
                class="object-image"
              >
                <template #error>
                  <div class="image-placeholder">
                    <el-icon><Picture /></el-icon>
                  </div>
                </template>
              </el-image>
              <div
                v-if="!task.object_urls?.length"
                class="image-placeholder image-placeholder--inline"
              >
                <el-icon><Picture /></el-icon>
                <span>暂无对象图片</span>
              </div>
            </div>
          </div>
        </div>
      </el-card>

      <!-- 审核结果 -->
      <el-card v-if="task.status === 'reviewing'" class="section-card">
        <template #header>
          <div class="section-card__title">
            <el-icon><DocumentChecked /></el-icon>
            <span>审核结果</span>
          </div>
        </template>
        <el-result
          :icon="getReviewIcon(reviewScore)"
          :title="`审核评分：${reviewScore}分`"
        >
          <template #extra>
            <el-alert
              v-if="reviewIssues.length > 0"
              title="审核问题"
              type="warning"
              :closable="false"
              show-icon
              class="review-issues-alert"
            >
              <ul class="review-issues-list">
                <li v-for="issue in reviewIssues" :key="issue">{{ issue }}</li>
              </ul>
            </el-alert>
            <el-button type="primary" size="large" @click="goReviewQueue">
              去复核队列审核
            </el-button>
          </template>
        </el-result>
      </el-card>

      <!-- 结果下载 -->
      <el-card
        v-if="task.status === 'completed' || task.status === 'reviewing'"
        class="section-card"
      >
        <template #header>
          <div class="section-card__title">
            <el-icon><Download /></el-icon>
            <span>结果下载</span>
          </div>
        </template>
        <div class="download-section">
          <div class="download-buttons">
            <el-button type="primary" @click="handleDownload('yolo')">
              <el-icon><Download /></el-icon>
              <span>下载YOLO格式</span>
            </el-button>
            <el-button type="primary" @click="handleDownload('coco')">
              <el-icon><Download /></el-icon>
              <span>下载COCO格式</span>
            </el-button>
            <el-button type="success" @click="handleDownload('synthetic')">
              <el-icon><Picture /></el-icon>
              <span>下载合成图</span>
            </el-button>
          </div>
          <div v-if="task.synthetic_image_urls?.length" class="synthetic-preview">
            <h4 class="asset-group__title">合成图预览</h4>
            <div class="synthetic-grid">
              <el-image
                v-for="(url, index) in task.synthetic_image_urls"
                :key="index"
                :src="url"
                :preview-src-list="task.synthetic_image_urls"
                fit="contain"
                class="synthetic-image"
              >
                <template #error>
                  <div class="image-placeholder">
                    <el-icon><Picture /></el-icon>
                  </div>
                </template>
              </el-image>
            </div>
          </div>
        </div>
      </el-card>

      <!-- 操作按钮 -->
      <div class="actions-bar">
        <el-button v-if="task.status === 'running'" type="danger" @click="handleCancel">
          <el-icon><Close /></el-icon>
          <span>取消任务</span>
        </el-button>
        <el-button v-if="task.status === 'failed'" type="danger" @click="handleDelete">
          <el-icon><Delete /></el-icon>
          <span>删除任务</span>
        </el-button>
        <el-button @click="handleBack">
          <el-icon><Back /></el-icon>
          <span>返回</span>
        </el-button>
      </div>
    </div>

    <!-- 空状态 -->
    <div v-else class="empty-state empty-state--card">
      <el-icon class="empty-state__icon"><WarningFilled /></el-icon>
      <div class="empty-state__title">未找到任务</div>
      <div class="empty-state__description">该任务可能已被删除或不存在</div>
      <el-button type="primary" @click="handleBack">返回列表</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft,
  Back,
  Picture,
  Download,
  Close,
  Delete,
  InfoFilled,
  Operation,
  Timer,
  DocumentChecked,
  WarningFilled,
  Clock,
  Loading,
  SuccessFilled,
  CircleCloseFilled,
} from '@element-plus/icons-vue'
import type { Task, TaskProgress, TaskNode } from '@/types'
import { useTaskStore } from '@/stores'
import { taskAPI } from '@/services/api'
import { wsClient } from '@/services/websocket'
import { useApi } from '@/composables/useApi'

const router = useRouter()
const route = useRoute()
const taskStore = useTaskStore()
const { call, confirm } = useApi()

const loading = ref(false)
const task = computed(() => taskStore.currentTask)
const taskProgress = computed(() => taskStore.taskProgress)

// 审核评分（静态展示，移除 Math.random）
const reviewScore = ref(85)
const reviewIssues = ref<string[]>(['插入位置不准确', '对象大小不合适'])

// WebSocket订阅取消函数
let unsubscribe: (() => void) | null = null

const handleBack = () => {
  router.push('/tasks/create')
}

const goReviewQueue = () => {
  router.push('/reviews')
}

const getStatusBadgeClass = (status: Task['status'] | undefined) => {
  const classMap: Record<string, string> = {
    pending: 'status-badge--neutral',
    running: 'status-badge--info',
    completed: 'status-badge--success',
    failed: 'status-badge--danger',
    reviewing: 'status-badge--warning'
  }
  return classMap[status || 'pending'] || 'status-badge--neutral'
}

const getStatusText = (status: Task['status'] | undefined) => {
  const textMap: Record<string, string> = {
    pending: '待执行',
    running: '执行中',
    completed: '已完成',
    failed: '已失败',
    reviewing: '待审核'
  }
  return textMap[status || 'pending'] || '未知'
}

const getProgressStatus = (status: Task['status'] | undefined) => {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'exception'
  return undefined
}

const getNodeBadgeClass = (status: TaskNode['status']) => {
  const classMap: Record<string, string> = {
    pending: 'status-badge--neutral',
    running: 'status-badge--info',
    completed: 'status-badge--success',
    failed: 'status-badge--danger'
  }
  return classMap[status] || 'status-badge--neutral'
}

const getNodeTimelineType = (status: TaskNode['status']) => {
  const typeMap: Record<string, string> = {
    pending: 'info',
    running: 'primary',
    completed: 'success',
    failed: 'danger'
  }
  return typeMap[status] || 'info'
}

const getNodeIcon = (status: TaskNode['status']) => {
  const iconMap: Record<string, any> = {
    pending: Clock,
    running: Loading,
    completed: SuccessFilled,
    failed: CircleCloseFilled
  }
  return iconMap[status] || Clock
}

const getNodeStatusText = (status: TaskNode['status']) => {
  const textMap: Record<string, string> = {
    pending: '待执行',
    running: '执行中',
    completed: '已完成',
    failed: '已失败'
  }
  return textMap[status] || '未知'
}

const formatDate = (date?: string) => {
  if (!date) return '未知'
  return new Date(date).toLocaleString('zh-CN')
}

const formatDuration = (seconds: number) => {
  const minutes = Math.floor(seconds / 60)
  const secs = seconds % 60
  if (minutes > 0) {
    return `${minutes}分${secs}秒`
  }
  return `${secs}秒`
}

const getReviewIcon = (score: number) => {
  if (score >= 80) return 'success'
  if (score >= 60) return 'warning'
  return 'error'
}

const handleDownload = (type: 'yolo' | 'coco' | 'synthetic') => {
  if (!task.value) return
  taskAPI.downloadResult(task.value.id, type)
  ElMessage.success('下载已开始')
}

const handleCancel = async () => {
  if (!task.value) return
  const ok = await confirm('确认取消该任务？', '取消任务', 'warning')
  if (!ok) return
  await call(() => taskStore.cancelTask(task.value!.id), { successMsg: '任务已取消' })
}

const handleDelete = async () => {
  if (!task.value) return
  const ok = await confirm('确认删除该任务？此操作不可恢复。', '删除任务', 'error')
  if (!ok) return
  const result = await call(() => taskStore.deleteTask(task.value!.id), { successMsg: '任务已删除' })
  if (result !== null) {
    router.push('/tasks/create')
  }
}

// WebSocket订阅任务进度
const subscribeToTaskProgress = async () => {
  const taskId = route.params.id as string
  if (!taskId) return

  try {
    await wsClient.connect()
    unsubscribe = wsClient.subscribeTaskProgress(taskId, (progress: TaskProgress) => {
      taskStore.updateTaskProgress(progress)
      ElMessage.info('任务进度更新')
    })
  } catch (error) {
    console.error('WebSocket连接失败:', error)
    // 使用Mock定时更新演示效果
    simulateProgressUpdate()
  }
}

// 模拟进度更新（用于开发演示）
const simulateProgressUpdate = () => {
  const interval = setInterval(() => {
    if (!taskProgress.value || taskProgress.value.status === 'completed' || taskProgress.value.status === 'failed') {
      clearInterval(interval)
      return
    }

    const newProgress = {
      ...taskProgress.value,
      progress_percentage: Math.min(taskProgress.value.progress_percentage + 10, 100),
      status: taskProgress.value.progress_percentage >= 90 ? 'completed' as TaskProgress['status'] : taskProgress.value.status
    }
    taskStore.updateTaskProgress(newProgress)
  }, 5000)

  // 在组件卸载时清理
  onUnmounted(() => clearInterval(interval))
}

// 生命周期
onMounted(async () => {
  const taskId = route.params.id as string
  loading.value = true
  await taskStore.fetchTask(taskId)
  loading.value = false

  // 订阅任务进度更新
  subscribeToTaskProgress()
})

onUnmounted(() => {
  if (unsubscribe) {
    unsubscribe()
  }
})
</script>

<style scoped lang="scss">
.task-detail-page {
  padding: var(--space-xl);
  max-width: var(--content-max-width);
  margin: 0 auto;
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

.page-header__title-row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-xs);
}

.back-btn {
  padding: var(--space-xs) var(--space-sm);
  color: var(--color-text-secondary);
}

.page-header__right {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.detail-skeleton {
  display: flex;
  flex-direction: column;
  gap: var(--space-xl);
}

.section-skeleton {
  padding: var(--space-xl);
}

.detail-content {
  display: flex;
  flex-direction: column;
  gap: var(--space-xl);
}

/* 统计卡片 */
.stat-cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-lg);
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
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  line-height: 1.2;
}

.stat-card__value--sm {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
}

/* 区块卡片 */
.section-card {
  border-radius: var(--radius-lg);
}

.section-card__title {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.section-card__title .el-icon {
  color: var(--color-primary);
  font-size: var(--font-size-xl);
}

/* 节点时间线 */
.nodes-timeline {
  padding: var(--space-sm) 0 0 var(--space-sm);
}

.node-card {
  min-width: 280px;
}

.node-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  margin-bottom: var(--space-sm);
}

.node-card__name {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.node-card__duration {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-sm);
}

.node-card__error {
  margin-top: var(--space-sm);
}

.node-card__output {
  margin-top: var(--space-sm);
}

.node-card__output pre {
  background-color: var(--color-bg-alt);
  padding: var(--space-md);
  border-radius: var(--radius-md);
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  overflow-x: auto;
}

/* 素材信息 */
.assets-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-xl);
}

.asset-group__title {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-md);
}

.background-image {
  width: 100%;
  max-width: 400px;
  height: 200px;
  border-radius: var(--radius-lg);
  background-color: var(--color-bg-alt);
  border: 1px solid var(--color-border-light);
}

.object-images {
  display: flex;
  gap: var(--space-md);
  flex-wrap: wrap;
}

.object-image {
  width: 120px;
  height: 120px;
  border-radius: var(--radius-md);
  background-color: var(--color-bg-alt);
  border: 1px solid var(--color-border-light);
}

.image-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--color-text-tertiary);
  font-size: 32px;
  width: 100%;
  height: 100%;
}

.image-placeholder--inline {
  flex-direction: row;
  gap: var(--space-sm);
  font-size: var(--font-size-sm);
  padding: var(--space-xl);
}

.image-placeholder span {
  margin-top: var(--space-sm);
  font-size: var(--font-size-sm);
}

.image-placeholder--inline span {
  margin-top: 0;
}

/* 审核结果 */
.review-issues-alert {
  margin-bottom: var(--space-lg);
  text-align: left;
}

.review-issues-list {
  margin: var(--space-sm) 0 0;
  padding-left: var(--space-lg);
}

.review-issues-list li {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  line-height: 1.6;
}

/* 下载区 */
.download-section {
  display: flex;
  flex-direction: column;
  gap: var(--space-xl);
}

.download-buttons {
  display: flex;
  gap: var(--space-md);
  flex-wrap: wrap;
}

.synthetic-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: var(--space-md);
}

.synthetic-image {
  width: 100%;
  aspect-ratio: 1;
  border-radius: var(--radius-md);
  background-color: var(--color-bg-alt);
  border: 1px solid var(--color-border-light);
}

/* 操作按钮区 */
.actions-bar {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-md);
  padding: var(--space-lg) 0;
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
  }

  .stat-cards {
    grid-template-columns: repeat(2, 1fr);
  }

  .assets-grid {
    grid-template-columns: 1fr;
  }

  .download-buttons {
    flex-direction: column;
  }

  .download-buttons .el-button {
    width: 100%;
  }

  .actions-bar {
    flex-direction: column-reverse;
  }

  .actions-bar .el-button {
    width: 100%;
  }
}
</style>
