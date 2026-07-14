<template>
  <div class="page-container job-detail-page">
    <!-- 顶部返回栏 -->
    <header class="detail-header">
      <el-button :icon="ArrowLeft" text @click="goBack">返回作业列表</el-button>
      <h1 class="page-title">作业详情</h1>
    </header>

    <!-- 骨架屏 -->
    <div v-if="loading && !job" class="skeleton-card">
      <el-skeleton :rows="10" animated />
    </div>

    <template v-else-if="job">
      <!-- 顶部信息卡片 -->
      <section class="info-card">
        <div class="info-card__top">
          <div class="info-card__left">
            <div class="info-card__id-row">
              <span class="info-card__label">作业ID</span>
              <span class="info-card__id">{{ job.job_id }}</span>
              <span class="status-badge" :class="getStatusBadgeClass(job.status)">
                <span class="status-badge__dot" :class="{ 'is-pulsing': job.status === 'running' }"></span>
                {{ getStatusText(job.status) }}
              </span>
            </div>
            <div class="info-card__meta">
              <div class="meta-item">
                <span class="meta-item__label">项目</span>
                <span class="meta-item__value">{{ projectName }}</span>
              </div>
              <div class="meta-item">
                <span class="meta-item__label">创建时间</span>
                <span class="meta-item__value">{{ formatDateTime(job.created_at) }}</span>
              </div>
            </div>
            <div class="info-card__config">
              <span class="config-label">配置摘要</span>
              <div class="config-tags">
                <el-tag size="small" type="info">目标 {{ job.config?.target_count ?? '-' }} 张</el-tag>
                <el-tag size="small" type="info">{{ augPresetText }}</el-tag>
                <el-tag
                  size="small"
                  v-for="fmt in (job.config?.export_formats ?? [])"
                  :key="fmt"
                  type="info"
                >{{ fmt.toUpperCase() }}</el-tag>
                <el-tag v-if="job.config?.enable_review" size="small" type="success">人工审核</el-tag>
                <el-tag v-if="job.config?.multi_defect" size="small" type="warning">多缺陷</el-tag>
              </div>
            </div>
          </div>
          <div class="info-card__actions">
            <el-button
              v-if="canRun"
              type="primary"
              :loading="running"
              @click="handleRun"
            >
              <el-icon><VideoPlay /></el-icon>
              运行作业
            </el-button>
            <el-button
              v-if="job.status === 'running'"
              type="warning"
              plain
              :loading="pausing"
              @click="handlePause"
            >暂停</el-button>
            <el-button
              v-else-if="job.status === 'paused'"
              type="success"
              plain
              :loading="resuming"
              @click="handleResume"
            >恢复</el-button>
            <el-button
              v-if="job.config?.enable_review"
              type="info"
              plain
              @click="goReview"
            >
              <el-icon><DocumentChecked /></el-icon>
              查看审核队列
            </el-button>
          </div>
        </div>
      </section>

      <!-- 进度仪表盘 -->
      <section class="dashboard-card">
        <div class="dashboard-card__header">
          <span class="section-title">进度仪表盘</span>
          <span v-if="progress.status" class="dashboard-card__hint">
            <el-icon v-if="job.status === 'running'" class="is-pulsing"><Loading /></el-icon>
            {{ progressHint }}
          </span>
        </div>
        <div class="dashboard-stats">
          <div
            v-for="card in dashboardCards"
            :key="card.key"
            class="dashboard-stat"
            :class="`dashboard-stat--${card.variant}`"
          >
            <div class="dashboard-stat__icon">
              <el-icon><component :is="card.icon" /></el-icon>
            </div>
            <div class="dashboard-stat__value">{{ card.value }}</div>
            <div class="dashboard-stat__label">{{ card.label }}</div>
          </div>
        </div>
        <div class="dashboard-progress">
          <div class="dashboard-progress__header">
            <span class="dashboard-progress__title">总体进度</span>
            <span class="dashboard-progress__percent">{{ overallPercent }}%</span>
          </div>
          <div class="dashboard-progress__bar">
            <div
              class="dashboard-progress__fill"
              :class="`dashboard-progress__fill--${progressFillVariant}`"
              :style="{ width: `${overallPercent}%` }"
            ></div>
          </div>
          <div class="dashboard-progress__legend">
            <span class="legend-item legend-item--success">
              <span class="legend-item__dot"></span>完成 {{ progress.completed ?? 0 }}
            </span>
            <span class="legend-item legend-item--danger">
              <span class="legend-item__dot"></span>失败 {{ progress.failed ?? 0 }}
            </span>
            <span class="legend-item legend-item--info">
              <span class="legend-item__dot"></span>运行 {{ progress.running ?? 0 }}
            </span>
            <span class="legend-item legend-item--neutral">
              <span class="legend-item__dot"></span>待处理 {{ progress.pending ?? 0 }}
            </span>
          </div>
        </div>
      </section>

      <!-- 子任务列表 -->
      <section class="subtask-card">
        <div class="subtask-card__header">
          <span class="section-title">子任务列表</span>
          <el-button :icon="Refresh" text :loading="loadingSubtasks" @click="loadSubtasks">刷新</el-button>
        </div>

        <el-tabs v-model="subtaskStatusFilter" @tab-change="onSubtaskTabChange">
          <el-tab-pane label="全部" name="" />
          <el-tab-pane label="待处理" name="pending" />
          <el-tab-pane label="运行中" name="running" />
          <el-tab-pane label="已完成" name="completed" />
          <el-tab-pane label="失败" name="failed" />
        </el-tabs>

        <el-table :data="subtasks" v-loading="loadingSubtasks" stripe style="width: 100%">
          <el-table-column label="预览" width="90" align="center">
            <template #default="{ row, $index }">
              <LazyImage
                v-if="row.result_path"
                :path="row.result_path"
                :size="120"
                :width="60"
                :height="60"
                fit="cover"
                :radius="4"
                class="cursor-pointer"
                @click="openSubtaskPreview($index)"
              />
              <span v-else class="text-muted">-</span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="130" align="center">
            <template #default="{ row }">
              <span class="status-badge" :class="getStatusBadgeClass(row.status)">
                <span class="status-badge__dot"></span>
                {{ getStatusText(row.status) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="缺陷IDs" min-width="220">
            <template #default="{ row }">
              <div v-if="row.defect_ids && row.defect_ids.length" class="defect-ids">
                <el-tag
                  v-for="did in row.defect_ids.slice(0, 3)"
                  :key="did"
                  size="small"
                  type="info"
                >{{ did }}</el-tag>
                <el-tooltip
                  v-if="row.defect_ids.length > 3"
                  :content="row.defect_ids.join(', ')"
                  placement="top"
                >
                  <el-tag size="small" type="info">+{{ row.defect_ids.length - 3 }}</el-tag>
                </el-tooltip>
              </div>
              <span v-else class="text-muted">-</span>
            </template>
          </el-table-column>
          <el-table-column label="结果路径" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">
              <span v-if="row.result_path" class="result-path">{{ row.result_path }}</span>
              <span v-else class="text-muted">-</span>
            </template>
          </el-table-column>
          <el-table-column label="耗时" width="120" align="center">
            <template #default="{ row }">
              <span class="num">{{ formatDuration(row) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" align="center" fixed="right">
            <template #default="{ row, $index }">
              <el-button
                v-if="row.result_path"
                size="small"
                @click="openSubtaskPreview($index)"
              >查看结果</el-button>
              <el-button
                v-if="row.status === 'failed'"
                size="small"
                type="danger"
                plain
                @click="viewError(row)"
              >错误详情</el-button>
            </template>
          </el-table-column>
        </el-table>

        <el-pagination
          v-model:current-page="subtaskPage"
          :page-size="subtaskPageSize"
          :total="subtaskTotal"
          layout="prev, pager, next, total"
          background
          @current-change="onSubtaskPageChange"
        />
      </section>
    </template>

    <!-- 空状态 -->
    <el-card v-else class="empty-card">
      <div class="empty-state">
        <el-icon class="empty-state__icon"><WarningFilled /></el-icon>
        <div class="empty-state__title">作业不存在</div>
        <div class="empty-state__description">该作业可能已被删除或ID无效</div>
        <el-button type="primary" @click="goBack">返回作业列表</el-button>
      </div>
    </el-card>

    <!-- 错误详情对话框 -->
    <el-dialog v-model="errorDialogVisible" title="子任务错误详情" width="640px">
      <div v-if="errorTask" class="error-detail">
        <div class="error-detail__row">
          <span class="error-detail__label">任务ID</span>
          <span class="error-detail__value">{{ errorTask.id || errorTask.task_id || '-' }}</span>
        </div>
        <div class="error-detail__row">
          <span class="error-detail__label">背景ID</span>
          <span class="error-detail__value">{{ errorTask.background_id || '-' }}</span>
        </div>
        <div class="error-detail__row">
          <span class="error-detail__label">状态</span>
          <span class="status-badge status-badge--danger">
            <span class="status-badge__dot"></span>
            失败
          </span>
        </div>
        <div class="error-detail__row error-detail__row--column">
          <span class="error-detail__label">错误信息</span>
          <pre class="error-detail__message">{{ errorTask.error || '未提供错误信息' }}</pre>
        </div>
      </div>
      <template #footer>
        <el-button type="primary" @click="errorDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 结果图片预览对话框 -->
    <ImagePreviewer
      v-model:visible="previewVisible"
      :paths="previewPaths"
      v-model:current-index="previewIndex"
      :total-count="previewTotalCount"
      :load-more="previewLoadMore"
      title="合成结果预览"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, markRaw } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft, Refresh, VideoPlay, DocumentChecked,
  Loading, List, CircleCheck, CircleClose, Clock,
  WarningFilled
} from '@element-plus/icons-vue'
import { synthesisAPI } from '@/services/api'
import { useApi } from '@/composables/useApi'
import LazyImage from '@/components/LazyImage.vue'
import ImagePreviewer from '@/components/ImagePreviewer.vue'

type JobStatus = 'pending' | 'running' | 'paused' | 'completed' | 'failed'
type StatusVariant = 'neutral' | 'info' | 'success' | 'danger' | 'warning'

interface JobConfig {
  target_count?: number
  multi_defect?: boolean
  max_defects_per_image?: number
  aug_preset?: string
  enable_review?: boolean
  enable_auto_filter?: boolean
  export_formats?: string[]
}

interface JobInfo {
  job_id: string
  project_id: string
  status: JobStatus
  config: JobConfig | null
  created_at: string
}

interface ProgressInfo {
  total: number
  completed: number
  failed: number
  running: number
  pending: number
  status: string
}

interface SubTask {
  id?: string
  task_id?: string
  job_id?: string
  background_id?: string
  defect_ids?: string[]
  status: JobStatus
  result_path?: string | null
  error?: string | null
  started_at?: string | null
  completed_at?: string | null
}

const route = useRoute()
const router = useRouter()
const jobId = route.params.id as string
const { call, confirm } = useApi()

const loading = ref(false)
const job = ref<JobInfo | null>(null)
const progress = ref<ProgressInfo>({} as ProgressInfo)
const projectName = ref<string>('')

const subtasks = ref<SubTask[]>([])
const loadingSubtasks = ref(false)
const subtaskStatusFilter = ref<string>('')
const subtaskPage = ref(1)
const subtaskPageSize = 20
const subtaskTotal = ref(0)

const running = ref(false)
const pausing = ref(false)
const resuming = ref(false)

const errorDialogVisible = ref(false)
const errorTask = ref<SubTask | null>(null)

// 结果预览
const previewVisible = ref(false)
const previewPaths = ref<string[]>([])
const previewIndex = ref(0)
const previewTotalCount = ref(0)
const previewNextPage = ref(1)

let progressTimer: ReturnType<typeof setInterval> | null = null

// === 计算属性 ===
const canRun = computed(() => {
  if (!job.value) return false
  return job.value.status === 'pending' || job.value.status === 'paused'
})

const augPresetText = computed(() => {
  const preset = job.value?.config?.aug_preset
  const map: Record<string, string> = {
    none: '无增强',
    light: '轻度增强',
    medium: '中度增强',
    heavy: '重度增强',
  }
  return map[preset || ''] || '无增强'
})

const overallPercent = computed(() => {
  const p = progress.value
  if (!p || !p.total || p.total === 0) return 0
  return Math.min(100, Math.round(((p.completed + (p.failed || 0)) / p.total) * 100))
})

const progressFillVariant = computed<StatusVariant>(() => {
  if (!job.value) return 'neutral'
  if (job.value.status === 'completed') return 'success'
  if (job.value.status === 'failed') return 'danger'
  if ((progress.value.failed || 0) > 0) return 'warning'
  return 'info'
})

const progressHint = computed(() => {
  if (!job.value) return ''
  if (job.value.status === 'running') return '运行中，每 5 秒自动刷新'
  if (job.value.status === 'paused') return '已暂停'
  if (job.value.status === 'completed') return '已完成'
  if (job.value.status === 'failed') return '已失败'
  return '等待运行'
})

const dashboardCards = computed(() => [
  { key: 'total', label: '总数', value: progress.value.total ?? 0, variant: 'neutral' as StatusVariant, icon: markRaw(List) },
  { key: 'completed', label: '完成', value: progress.value.completed ?? 0, variant: 'success' as StatusVariant, icon: markRaw(CircleCheck) },
  { key: 'failed', label: '失败', value: progress.value.failed ?? 0, variant: 'danger' as StatusVariant, icon: markRaw(CircleClose) },
  { key: 'running', label: '运行中', value: progress.value.running ?? 0, variant: 'info' as StatusVariant, icon: markRaw(Loading) },
  { key: 'pending', label: '待处理', value: progress.value.pending ?? 0, variant: 'warning' as StatusVariant, icon: markRaw(Clock) },
])

const paginatedSubtasks = computed(() => subtasks.value)
// 保留 computed 引用避免 TS 未使用告警
void paginatedSubtasks

// === 数据加载 ===
const loadJob = async () => {
  loading.value = true
  try {
    const res: any = await synthesisAPI.jobs.get(jobId)
    const data = res?.data ?? res
    job.value = data as JobInfo
    if (data?.project_id) {
      await loadProjectName(data.project_id)
    }
  } catch (error: any) {
    ElMessage.error('加载作业失败：' + (error?.message || '未知错误'))
    job.value = null
  } finally {
    loading.value = false
  }
}

const loadProjectName = async (projectId: string) => {
  try {
    const res: any = await synthesisAPI.projects.get(projectId)
    const data = res?.data ?? res
    projectName.value = data?.name || projectId
  } catch {
    projectName.value = projectId
  }
}

const loadProgress = async () => {
  try {
    const res: any = await synthesisAPI.jobs.getProgress(jobId)
    progress.value = (res?.data ?? res) ?? ({} as ProgressInfo)
  } catch (error) {
    console.error('加载进度失败:', error)
  }
}

const loadSubtasks = async () => {
  loadingSubtasks.value = true
  try {
    const res: any = await synthesisAPI.jobs.listSubtasksPaginated(jobId, {
      page: subtaskPage.value,
      page_size: subtaskPageSize,
      status: subtaskStatusFilter.value || undefined,
    })
    const data = res?.data ?? res
    subtasks.value = data?.items ?? []
    subtaskTotal.value = data?.total ?? 0
  } catch (error: any) {
    ElMessage.error('加载子任务失败：' + (error?.message || '未知错误'))
  } finally {
    loadingSubtasks.value = false
  }
}

const loadAll = async () => {
  await Promise.all([loadJob(), loadProgress(), loadSubtasks()])
}

const onSubtaskTabChange = () => {
  subtaskPage.value = 1
  loadSubtasks()
}

const onSubtaskPageChange = (page: number) => {
  subtaskPage.value = page
  loadSubtasks()
}

// === 轮询 ===
const startPolling = () => {
  stopPolling()
  progressTimer = setInterval(async () => {
    await loadProgress()
    if (job.value && (job.value.status === 'running' || job.value.status === 'pending')) {
      await loadSubtasks()
      // 同时刷新作业状态，避免一直停留在 running
      if (progress.value.status && progress.value.status !== job.value.status) {
        await loadJob()
      }
    }
  }, 5000)
}

const stopPolling = () => {
  if (progressTimer) {
    clearInterval(progressTimer)
    progressTimer = null
  }
}

// === 操作 ===
const handleRun = async () => {
  const ok = await confirm(`确认运行作业「${jobId}」？`, '运行作业', 'info')
  if (!ok) return
  running.value = true
  const res = await call<{ total?: number; completed?: number; failed?: number } | null>(
    () => synthesisAPI.jobs.run(jobId),
    { successMsg: '作业已启动', errorMsg: '运行失败' }
  )
  running.value = false
  if (res !== null) {
    if (res && (res.total !== undefined || res.completed !== undefined)) {
      ElMessage.info(`总任务：${res.total ?? 0}，已完成：${res.completed ?? 0}，失败：${res.failed ?? 0}`)
    }
    await loadAll()
    startPolling()
  }
}

const handlePause = async () => {
  const ok = await confirm(`确认暂停作业「${jobId}」？`, '暂停作业', 'warning')
  if (!ok) return
  pausing.value = true
  const res = await call<void>(
    () => synthesisAPI.jobs.pause(jobId),
    { successMsg: '作业已暂停', errorMsg: '暂停失败' }
  )
  pausing.value = false
  if (res !== null) {
    await loadAll()
  }
}

const handleResume = async () => {
  const ok = await confirm(`确认恢复作业「${jobId}」？`, '恢复作业', 'info')
  if (!ok) return
  resuming.value = true
  const res = await call<void>(
    () => synthesisAPI.jobs.resume(jobId),
    { successMsg: '作业已恢复', errorMsg: '恢复失败' }
  )
  resuming.value = false
  if (res !== null) {
    await loadAll()
    startPolling()
  }
}

// 子任务结果预览
const openSubtaskPreview = (index: number) => {
  const paths = subtasks.value.map((s) => s.result_path).filter(Boolean) as string[]
  if (paths.length === 0) return
  previewPaths.value = paths
  previewIndex.value = index
  previewTotalCount.value = subtaskTotal.value
  previewNextPage.value = subtaskPage.value + 1
  previewVisible.value = true
}

// 加载更多子任务结果（无限翻页）
const previewLoadMore = async (): Promise<string[]> => {
  const nextPage = previewNextPage.value
  try {
    const data = await call(() =>
      synthesisAPI.jobs.listSubtasksPaginated(jobId, {
        page: nextPage,
        page_size: subtaskPageSize,
        status: subtaskStatusFilter.value || undefined,
      })
    ) as any
    if (!data) return []
    previewNextPage.value = nextPage + 1
    return (data.items || [])
      .map((s: any) => s.result_path)
      .filter(Boolean) as string[]
  } catch {
    return []
  }
}

const viewError = (row: SubTask) => {
  errorTask.value = row
  errorDialogVisible.value = true
}

const goReview = () => {
  router.push(`/synthesis/review/${jobId}`)
}

const goBack = () => {
  router.push('/synthesis/jobs')
}

// === 工具方法 ===
const getStatusBadgeClass = (status: JobStatus): string => {
  const map: Record<JobStatus, string> = {
    running: 'status-badge--info',
    completed: 'status-badge--success',
    failed: 'status-badge--danger',
    paused: 'status-badge--warning',
    pending: 'status-badge--neutral',
  }
  return map[status] || 'status-badge--neutral'
}

const getStatusText = (status: JobStatus): string => {
  const map: Record<JobStatus, string> = {
    pending: '待处理',
    running: '运行中',
    completed: '已完成',
    failed: '失败',
    paused: '已暂停',
  }
  return map[status] || status
}

const formatDateTime = (dateString: string): string => {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleString('zh-CN')
}

const formatDuration = (row: SubTask): string => {
  if (!row.started_at) return '-'
  const start = new Date(row.started_at).getTime()
  const end = row.completed_at ? new Date(row.completed_at).getTime() : Date.now()
  const diff = end - start
  if (diff < 0) return '-'
  if (diff < 1000) return `${diff}ms`
  if (diff < 60000) return `${(diff / 1000).toFixed(1)}s`
  if (diff < 3600000) return `${Math.floor(diff / 60000)}m${Math.floor((diff % 60000) / 1000)}s`
  return `${Math.floor(diff / 3600000)}h${Math.floor((diff % 3600000) / 60000)}m`
}

onMounted(async () => {
  await loadAll()
  if (job.value && (job.value.status === 'running' || job.value.status === 'pending')) {
    startPolling()
  }
})

onBeforeUnmount(() => {
  stopPolling()
})
</script>

<style scoped lang="scss">
.job-detail-page {
  padding-bottom: var(--space-2xl);
}

.detail-header {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  margin-bottom: var(--space-xl);

  .page-title {
    margin-bottom: 0;
  }
}

.skeleton-card {
  margin-bottom: var(--space-lg);
}

/* 信息卡片 */
.info-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
  padding: var(--space-xl);
  margin-bottom: var(--space-lg);

  &__top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: var(--space-xl);
  }

  &__left {
    flex: 1;
    min-width: 0;
  }

  &__id-row {
    display: flex;
    align-items: center;
    gap: var(--space-md);
    flex-wrap: wrap;
    margin-bottom: var(--space-md);
  }

  &__label {
    font-size: var(--font-size-sm);
    color: var(--color-text-tertiary);
  }

  &__id {
    font-family: var(--font-mono);
    font-size: var(--font-size-base);
    font-weight: var(--font-weight-semibold);
    color: var(--color-text-primary);
    background: var(--color-bg-alt);
    padding: 2px 10px;
    border-radius: var(--radius-md);
  }

  &__meta {
    display: flex;
    gap: var(--space-2xl);
    margin-bottom: var(--space-md);
    flex-wrap: wrap;
  }

  &__config {
    display: flex;
    flex-direction: column;
    gap: var(--space-sm);
  }

  &__actions {
    display: flex;
    flex-direction: column;
    gap: var(--space-sm);
    flex-shrink: 0;
  }
}

.meta-item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);

  &__label {
    font-size: var(--font-size-sm);
    color: var(--color-text-tertiary);
  }

  &__value {
    font-size: var(--font-size-base);
    color: var(--color-text-primary);
    font-weight: var(--font-weight-medium);
  }
}

.config-label {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
}

.config-tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

/* 仪表盘 */
.dashboard-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
  padding: var(--space-xl);
  margin-bottom: var(--space-lg);

  &__header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: var(--space-lg);
  }

  &__hint {
    display: flex;
    align-items: center;
    gap: var(--space-xs);
    font-size: var(--font-size-sm);
    color: var(--color-text-tertiary);
  }
}

.dashboard-stats {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: var(--space-md);
  margin-bottom: var(--space-xl);
}

.dashboard-stat {
  text-align: center;
  padding: var(--space-lg) var(--space-sm);
  background: var(--color-bg-alt);
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  transition: all var(--transition-base);

  &__icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    border-radius: var(--radius-full);
    margin-bottom: var(--space-sm);
    font-size: 16px;
  }

  &__value {
    font-size: var(--font-size-2xl);
    font-weight: var(--font-weight-bold);
    color: var(--color-text-primary);
    line-height: 1.2;
  }

  &__label {
    font-size: var(--font-size-xs);
    color: var(--color-text-tertiary);
    margin-top: 2px;
  }

  &--neutral .dashboard-stat__icon {
    background: var(--color-bg);
    color: var(--color-text-secondary);
  }

  &--success {
    background: var(--color-success-bg);
    .dashboard-stat__icon {
      background: var(--color-success);
      color: white;
    }
    .dashboard-stat__value {
      color: var(--color-success);
    }
  }

  &--danger {
    background: var(--color-danger-bg);
    .dashboard-stat__icon {
      background: var(--color-danger);
      color: white;
    }
    .dashboard-stat__value {
      color: var(--color-danger);
    }
  }

  &--info {
    background: var(--color-info-bg);
    .dashboard-stat__icon {
      background: var(--color-info);
      color: white;
    }
    .dashboard-stat__value {
      color: var(--color-info);
    }
  }

  &--warning {
    background: var(--color-warning-bg);
    .dashboard-stat__icon {
      background: var(--color-warning);
      color: white;
    }
    .dashboard-stat__value {
      color: var(--color-warning);
    }
  }
}

.dashboard-progress {
  &__header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: var(--space-sm);
  }

  &__title {
    font-size: var(--font-size-base);
    font-weight: var(--font-weight-semibold);
    color: var(--color-text-primary);
  }

  &__percent {
    font-size: var(--font-size-lg);
    font-weight: var(--font-weight-bold);
    color: var(--color-primary);
    font-variant-numeric: tabular-nums;
  }

  &__bar {
    height: 12px;
    background: var(--color-bg-alt);
    border-radius: var(--radius-full);
    overflow: hidden;
  }

  &__fill {
    height: 100%;
    border-radius: var(--radius-full);
    transition: width var(--transition-base);
    background: var(--color-info);

    &--success { background: var(--color-success); }
    &--danger { background: var(--color-danger); }
    &--warning { background: var(--color-warning); }
    &--info { background: var(--color-info); }
    &--neutral { background: var(--color-text-tertiary); }
  }

  &__legend {
    display: flex;
    gap: var(--space-lg);
    margin-top: var(--space-md);
    flex-wrap: wrap;
  }
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);

  &__dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: currentColor;
  }

  &--success { color: var(--color-success); }
  &--danger { color: var(--color-danger); }
  &--info { color: var(--color-info); }
  &--neutral { color: var(--color-text-tertiary); }
}

/* 子任务卡片 */
.subtask-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
  padding: var(--space-xl);

  &__header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: var(--space-md);
  }
}

/* 状态徽章 */
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: var(--radius-full);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-medium);

  &__dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background-color: currentColor;

    &.is-pulsing {
      animation: pulse 1.4s ease-in-out infinite;
    }
  }

  &--info {
    background-color: var(--color-info-bg);
    color: var(--color-info);
  }

  &--success {
    background-color: var(--color-success-bg);
    color: var(--color-success);
  }

  &--danger {
    background-color: var(--color-danger-bg);
    color: var(--color-danger);
  }

  &--warning {
    background-color: var(--color-warning-bg);
    color: var(--color-warning);
  }

  &--neutral {
    background-color: var(--color-bg-alt);
    color: var(--color-text-secondary);
  }
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.is-pulsing {
  animation: pulse 1.4s ease-in-out infinite;
}

.defect-ids {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.result-path {
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  word-break: break-all;
}

.num {
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.text-muted {
  color: var(--color-text-tertiary);
}

.cursor-pointer {
  cursor: pointer;
}

.preview-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 400px;
  max-height: 80vh;
  overflow: auto;
}

.preview-img {
  max-width: 100%;
  max-height: 80vh;
  object-fit: contain;
  border-radius: var(--radius-md);
}

.empty-card {
  border-radius: var(--radius-lg);
}

/* 错误详情对话框 */
.error-detail {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);

  &__row {
    display: flex;
    align-items: center;
    gap: var(--space-md);

    &--column {
      flex-direction: column;
      align-items: flex-start;
      gap: var(--space-sm);
    }
  }

  &__label {
    font-size: var(--font-size-sm);
    color: var(--color-text-tertiary);
    min-width: 80px;
  }

  &__value {
    font-size: var(--font-size-base);
    color: var(--color-text-primary);
    font-weight: var(--font-weight-medium);
  }

  &__message {
    width: 100%;
    background: var(--color-danger-bg);
    color: var(--color-danger);
    padding: var(--space-md);
    border-radius: var(--radius-md);
    font-family: var(--font-mono);
    font-size: var(--font-size-sm);
    white-space: pre-wrap;
    word-break: break-all;
    max-height: 240px;
    overflow-y: auto;
  }
}

:deep(.el-pagination) {
  justify-content: flex-end;
  padding-top: var(--space-lg);
}

@media (max-width: 1024px) {
  .dashboard-stats {
    grid-template-columns: repeat(3, 1fr);
  }

  .info-card__top {
    flex-direction: column;
  }

  .info-card__actions {
    flex-direction: row;
    flex-wrap: wrap;
  }
}

@media (max-width: 640px) {
  .dashboard-stats {
    grid-template-columns: repeat(2, 1fr);
  }

  .info-card__meta {
    flex-direction: column;
    gap: var(--space-sm);
  }
}
</style>
