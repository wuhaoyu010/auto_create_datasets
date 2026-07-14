<template>
  <div class="page-container job-list-page">
    <!-- 页头 -->
    <header class="page-header">
      <div class="page-header__title-row">
        <h1 class="page-title">批量作业</h1>
        <el-button :icon="Refresh" circle text @click="loadJobs" :loading="loading" />
      </div>
      <p class="page-subtitle">管理合成数据集批量生成任务</p>
    </header>

    <!-- 统计卡片 -->
    <section class="stats-grid">
      <div
        v-for="card in statCards"
        :key="card.key"
        class="stat-card"
        :class="`stat-card--${card.variant}`"
      >
        <div class="stat-card__icon">
          <el-icon :size="22"><component :is="card.icon" /></el-icon>
        </div>
        <div class="stat-card__body">
          <div class="stat-card__value">{{ card.value }}</div>
          <div class="stat-card__label">{{ card.label }}</div>
        </div>
      </div>
    </section>

    <!-- 工具栏 -->
    <section class="toolbar">
      <div class="toolbar__left">
        <span class="toolbar__label">项目筛选</span>
        <el-select
          v-model="projectFilter"
          placeholder="全部项目"
          clearable
          filterable
          style="width: 240px"
          @change="onFilterChange"
        >
          <el-option label="全部项目" value="" />
          <el-option
            v-for="p in projects"
            :key="p.id"
            :label="p.name"
            :value="p.id"
          />
        </el-select>
      </div>
    </section>

    <!-- 骨架屏 -->
    <div v-if="loading" class="skeleton-card">
      <el-skeleton :rows="8" animated />
    </div>

    <!-- 空状态 -->
    <el-card v-else-if="jobs.length === 0" class="empty-card">
      <div class="empty-state">
        <el-icon class="empty-state__icon"><DataLine /></el-icon>
        <div class="empty-state__title">暂无批量作业</div>
        <div class="empty-state__description">前往项目详情页创建您的第一个合成作业</div>
        <el-button type="primary" @click="goProjects">浏览项目</el-button>
      </div>
    </el-card>

    <!-- 表格 -->
    <el-card v-else class="table-card">
      <el-table :data="paginatedJobs" stripe style="width: 100%">
        <el-table-column label="状态" width="130" align="center">
          <template #default="{ row }">
            <span class="status-badge" :class="getStatusBadgeClass(row.status)">
              <span class="status-badge__dot" :class="{ 'is-pulsing': row.status === 'running' }"></span>
              {{ getStatusText(row.status) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="进度" min-width="220">
          <template #default="{ row }">
            <div class="progress-cell">
              <el-progress
                :percentage="getPercent(row)"
                :status="getProgressStatus(row)"
                :stroke-width="8"
                :show-text="true"
              />
            </div>
          </template>
        </el-table-column>
        <el-table-column label="项目" min-width="160">
          <template #default="{ row }">
            <span class="project-name">{{ getProjectName(row.project_id) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="总数" width="90" align="center">
          <template #default="{ row }">
            <span class="num">{{ getTotal(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="完成" width="90" align="center">
          <template #default="{ row }">
            <span class="num num--success">{{ getCompleted(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="失败" width="90" align="center">
          <template #default="{ row }">
            <span class="num" :class="{ 'num--danger': getFailed(row) > 0 }">{{ getFailed(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="160">
          <template #default="{ row }">
            <el-tooltip :content="formatDateTime(row.created_at)" placement="top">
              <span class="text-secondary">{{ formatRelativeTime(row.created_at) }}</span>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="center" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="goDetail(row.job_id)">详情</el-button>
            <el-button
              v-if="row.status === 'running'"
              size="small"
              type="warning"
              plain
              @click="handlePause(row)"
            >暂停</el-button>
            <el-button
              v-else-if="row.status === 'paused'"
              size="small"
              type="success"
              plain
              @click="handleResume(row)"
            >恢复</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="currentPage"
        :page-size="pageSize"
        :total="jobs.length"
        layout="prev, pager, next, total"
        background
      />
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, markRaw } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  Refresh, DataLine, List, Loading,
  CircleCheck, CircleClose
} from '@element-plus/icons-vue'
import { synthesisAPI } from '@/services/api'
import { useApi } from '@/composables/useApi'

interface JobRow {
  job_id: string
  project_id: string
  status: 'pending' | 'running' | 'paused' | 'completed' | 'failed'
  config: {
    target_count?: number
    multi_defect?: boolean
    max_defects_per_image?: number
    aug_preset?: string
    enable_review?: boolean
    enable_auto_filter?: boolean
    export_formats?: string[]
  } | null
  total_tasks?: number
  completed?: number
  failed?: number
  running?: number
  pending?: number
  created_at: string
}

interface ProjectOption {
  id: string
  name: string
}

interface ProgressInfo {
  total: number
  completed: number
  failed: number
  running: number
  pending: number
  status: string
}

type StatusVariant = 'neutral' | 'info' | 'success' | 'danger' | 'warning'

const router = useRouter()
const { call, confirm } = useApi()

const loading = ref(false)
const jobs = ref<JobRow[]>([])
const projects = ref<ProjectOption[]>([])
const projectFilter = ref<string>('')
const progressMap = ref<Record<string, ProgressInfo>>({})

const currentPage = ref(1)
const pageSize = 20

let progressTimer: ReturnType<typeof setInterval> | null = null

// === 计算属性 ===
const stats = computed(() => {
  const total = jobs.value.length
  const running = jobs.value.filter(j => j.status === 'running').length
  const completed = jobs.value.filter(j => j.status === 'completed').length
  const failed = jobs.value.filter(j => j.status === 'failed').length
  return { total, running, completed, failed }
})

const statCards = computed(() => [
  { key: 'total', label: '总计', value: stats.value.total, variant: 'neutral' as StatusVariant, icon: markRaw(List) },
  { key: 'running', label: '运行中', value: stats.value.running, variant: 'info' as StatusVariant, icon: markRaw(Loading) },
  { key: 'completed', label: '已完成', value: stats.value.completed, variant: 'success' as StatusVariant, icon: markRaw(CircleCheck) },
  { key: 'failed', label: '失败', value: stats.value.failed, variant: 'danger' as StatusVariant, icon: markRaw(CircleClose) },
])

const paginatedJobs = computed(() => {
  const start = (currentPage.value - 1) * pageSize
  return jobs.value.slice(start, start + pageSize)
})

// === 数据加载 ===
const loadProjects = async () => {
  try {
    const res: any = await synthesisAPI.projects.list()
    const data = res?.data ?? res
    const list = Array.isArray(data) ? data : (data?.items ?? [])
    projects.value = list.map((p: any) => ({ id: p.project_id || p.id, name: p.name }))
  } catch (error) {
    console.error('加载项目列表失败:', error)
  }
}

const loadJobs = async () => {
  loading.value = true
  try {
    const res: any = await synthesisAPI.jobs.list(projectFilter.value || undefined)
    const data = res?.data ?? res
    jobs.value = Array.isArray(data) ? data : (data?.items ?? [])
    currentPage.value = 1
    await loadAllProgress()
    startProgressPolling()
  } catch (error: any) {
    ElMessage.error('加载作业列表失败：' + (error?.message || '未知错误'))
  } finally {
    loading.value = false
  }
}

const loadAllProgress = async () => {
  await Promise.all(
    jobs.value
      .filter(j => j.status === 'running' || j.status === 'pending')
      .map(j => loadProgress(j.job_id))
  )
}

const loadProgress = async (jobId: string) => {
  try {
    const res: any = await synthesisAPI.jobs.getProgress(jobId)
    progressMap.value[jobId] = res?.data ?? res
  } catch (error) {
    console.error('加载进度失败:', error)
  }
}

const onFilterChange = () => {
  loadJobs()
}

// === 轮询 ===
const startProgressPolling = () => {
  stopProgressPolling()
  const hasActive = jobs.value.some(j => j.status === 'running' || j.status === 'pending')
  if (!hasActive) return
  progressTimer = setInterval(async () => {
    await loadAllProgress()
  }, 5000)
}

const stopProgressPolling = () => {
  if (progressTimer) {
    clearInterval(progressTimer)
    progressTimer = null
  }
}

// === 工具方法 ===
const getProgress = (row: JobRow): ProgressInfo | undefined => {
  return progressMap.value[row.job_id]
}

const getTotal = (row: JobRow): number => {
  const p = getProgress(row)
  if (p && p.total) return p.total
  return row.total_tasks ?? row.config?.target_count ?? 0
}

const getCompleted = (row: JobRow): number => {
  const p = getProgress(row)
  return p?.completed ?? row.completed ?? 0
}

const getFailed = (row: JobRow): number => {
  const p = getProgress(row)
  return p?.failed ?? row.failed ?? 0
}

const getPercent = (row: JobRow): number => {
  const total = getTotal(row)
  if (!total || total === 0) return 0
  const done = getCompleted(row) + getFailed(row)
  return Math.min(100, Math.round((done / total) * 100))
}

const getProgressStatus = (row: JobRow): 'success' | 'exception' | 'warning' | undefined => {
  if (row.status === 'completed') return 'success'
  if (row.status === 'failed') return 'exception'
  const failed = getFailed(row)
  if (failed > 0 && getPercent(row) >= 100) return 'exception'
  return undefined
}

const getProjectName = (projectId: string): string => {
  const p = projects.value.find(p => p.id === projectId)
  return p?.name || projectId
}

const getStatusBadgeClass = (status: JobRow['status']): string => {
  const map: Record<JobRow['status'], string> = {
    running: 'status-badge--info',
    completed: 'status-badge--success',
    failed: 'status-badge--danger',
    paused: 'status-badge--warning',
    pending: 'status-badge--neutral',
  }
  return map[status] || 'status-badge--neutral'
}

const getStatusText = (status: JobRow['status']): string => {
  const map: Record<JobRow['status'], string> = {
    pending: '待处理',
    running: '运行中',
    completed: '已完成',
    failed: '失败',
    paused: '已暂停',
  }
  return map[status] || status
}

const formatRelativeTime = (dateString: string): string => {
  if (!dateString) return '-'
  const date = new Date(dateString)
  const now = new Date()
  const diff = now.getTime() - date.getTime()
  const seconds = Math.floor(diff / 1000)
  const minutes = Math.floor(seconds / 60)
  const hours = Math.floor(minutes / 60)
  const days = Math.floor(hours / 24)
  if (days > 7) return formatDateTime(dateString)
  if (days > 0) return `${days} 天前`
  if (hours > 0) return `${hours} 小时前`
  if (minutes > 0) return `${minutes} 分钟前`
  return '刚刚'
}

const formatDateTime = (dateString: string): string => {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleString('zh-CN')
}

// === 操作 ===
const handlePause = async (row: JobRow) => {
  const ok = await confirm(`确认暂停作业「${row.job_id}」？`, '暂停作业', 'warning')
  if (!ok) return
  const res = await call<void>(
    () => synthesisAPI.jobs.pause(row.job_id),
    { successMsg: '作业已暂停', errorMsg: '暂停失败' }
  )
  if (res !== null) {
    await loadJobs()
  }
}

const handleResume = async (row: JobRow) => {
  const ok = await confirm(`确认恢复作业「${row.job_id}」？`, '恢复作业', 'info')
  if (!ok) return
  const res = await call<void>(
    () => synthesisAPI.jobs.resume(row.job_id),
    { successMsg: '作业已恢复', errorMsg: '恢复失败' }
  )
  if (res !== null) {
    await loadJobs()
  }
}

const goDetail = (id: string) => {
  router.push(`/synthesis/jobs/${id}`)
}

const goProjects = () => {
  router.push('/synthesis/projects')
}

onMounted(async () => {
  await loadProjects()
  await loadJobs()
})

onBeforeUnmount(() => {
  stopProgressPolling()
})
</script>

<style scoped lang="scss">
.job-list-page {
  padding-bottom: var(--space-2xl);
}

.page-header {
  margin-bottom: var(--space-xl);

  &__title-row {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
  }

  .page-title {
    margin-bottom: 0;
  }
}

/* 统计卡片 */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-lg);
  margin-bottom: var(--space-xl);
}

.stat-card {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-lg) var(--space-xl);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
  transition: box-shadow var(--transition-base), transform var(--transition-base);

  &:hover {
    box-shadow: var(--shadow-sm);
    transform: translateY(-1px);
  }

  &__icon {
    width: 44px;
    height: 44px;
    border-radius: var(--radius-md);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  &__body {
    flex: 1;
    min-width: 0;
  }

  &__value {
    font-size: var(--font-size-2xl);
    font-weight: var(--font-weight-bold);
    color: var(--color-text-primary);
    line-height: 1.2;
  }

  &__label {
    font-size: var(--font-size-sm);
    color: var(--color-text-tertiary);
    margin-top: 2px;
  }

  &--neutral .stat-card__icon {
    background: var(--color-bg-alt);
    color: var(--color-text-secondary);
  }

  &--info .stat-card__icon {
    background: var(--color-info-bg);
    color: var(--color-info);
  }

  &--success .stat-card__icon {
    background: var(--color-success-bg);
    color: var(--color-success);
  }

  &--danger .stat-card__icon {
    background: var(--color-danger-bg);
    color: var(--color-danger);
  }
}

/* 工具栏 */
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-lg);

  &__left {
    display: flex;
    align-items: center;
    gap: var(--space-md);
  }

  &__label {
    font-size: var(--font-size-base);
    color: var(--color-text-secondary);
    font-weight: var(--font-weight-medium);
  }
}

.skeleton-card {
  margin-bottom: var(--space-lg);
}

.empty-card {
  border-radius: var(--radius-lg);
}

/* 表格 */
.table-card {
  border-radius: var(--radius-lg);
}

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

.progress-cell {
  display: flex;
  align-items: center;
}

.project-name {
  font-weight: var(--font-weight-medium);
  color: var(--color-text-primary);
}

.num {
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);

  &--success {
    color: var(--color-success);
  }

  &--danger {
    color: var(--color-danger);
  }
}

.text-secondary {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

:deep(.el-pagination) {
  justify-content: flex-end;
  padding-top: var(--space-lg);
}

@media (max-width: 1024px) {
  .stats-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 640px) {
  .stats-grid {
    grid-template-columns: 1fr;
  }
}
</style>
