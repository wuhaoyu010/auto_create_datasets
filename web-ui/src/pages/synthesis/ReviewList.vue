<template>
  <div class="page-container review-list-page">
    <!-- 页头 -->
    <header class="page-header">
      <div class="page-header__title-row">
        <h1 class="page-title">审核队列</h1>
        <el-button :icon="Refresh" circle text @click="loadAll" :loading="loading" />
      </div>
      <p class="page-subtitle">查看和管理所有待审核的合成结果</p>
    </header>

    <!-- 汇总卡片 -->
    <section class="summary-grid">
      <div
        v-for="card in summaryCards"
        :key="card.key"
        class="summary-card"
        :class="`summary-card--${card.variant}`"
      >
        <div class="summary-card__icon">
          <el-icon :size="22"><component :is="card.icon" /></el-icon>
        </div>
        <div class="summary-card__body">
          <div class="summary-card__value">{{ card.value }}</div>
          <div class="summary-card__label">{{ card.label }}</div>
        </div>
      </div>
    </section>

    <!-- 骨架屏 -->
    <div v-if="loading" class="skeleton-card">
      <el-skeleton :rows="6" animated />
    </div>

    <!-- 空状态 -->
    <el-card v-else-if="reviewJobs.length === 0" class="empty-card">
      <div class="empty-state">
        <el-icon class="empty-state__icon"><DocumentChecked /></el-icon>
        <div class="empty-state__title">暂无待审核作业</div>
        <div class="empty-state__description">
          没有启用人工审核的作业，或所有审核项已处理完毕
        </div>
        <el-button type="primary" @click="goJobs">查看作业列表</el-button>
      </div>
    </el-card>

    <!-- 表格 -->
    <el-card v-else class="table-card">
      <el-table :data="reviewJobs" stripe style="width: 100%">
        <el-table-column label="作业" min-width="220">
          <template #default="{ row }">
            <div class="job-cell">
              <span class="job-cell__id">{{ row.id }}</span>
              <span v-if="row.projectName" class="job-cell__project">
                {{ row.projectName }}
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="130" align="center">
          <template #default="{ row }">
            <span class="status-badge" :class="getJobStatusBadgeClass(row.status)">
              <span class="status-badge__dot"></span>
              {{ getJobStatusText(row.status) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="待审核" width="120" align="center">
          <template #default="{ row }">
            <span class="num" :class="{ 'num--warning': row.pending > 0 }">
              {{ row.pending }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="已通过" width="120" align="center">
          <template #default="{ row }">
            <span class="num num--success">{{ row.approved }}</span>
          </template>
        </el-table-column>
        <el-table-column label="已拒绝" width="120" align="center">
          <template #default="{ row }">
            <span class="num" :class="{ 'num--danger': row.rejected > 0 }">
              {{ row.rejected }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="总计" width="100" align="center">
          <template #default="{ row }">
            <span class="num num--muted">{{ row.total }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.pending > 0"
              type="primary"
              size="small"
              @click="startReview(row.id)"
            >
              <el-icon><DocumentChecked /></el-icon>
              开始审核
            </el-button>
            <el-button
              v-else
              size="small"
              disabled
            >无待审核</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, markRaw } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  Refresh, DocumentChecked, Clock, CircleCheck, CircleClose
} from '@element-plus/icons-vue'
import { synthesisAPI } from '@/services/api'

type JobStatus = 'pending' | 'running' | 'paused' | 'completed' | 'failed'
type StatusVariant = 'neutral' | 'info' | 'success' | 'danger' | 'warning'

interface ReviewJobRow {
  id: string
  project_id: string
  projectName: string
  status: JobStatus
  pending: number
  approved: number
  rejected: number
  total: number
}

interface ProjectOption {
  id: string
  name: string
}

const router = useRouter()

const loading = ref(false)
const reviewJobs = ref<ReviewJobRow[]>([])

// === 计算属性 ===
const summaryCards = computed(() => [
  {
    key: 'jobs',
    label: '审核作业数',
    value: reviewJobs.value.length,
    variant: 'neutral' as StatusVariant,
    icon: markRaw(DocumentChecked),
  },
  {
    key: 'pending',
    label: '待审核',
    value: reviewJobs.value.reduce((sum, j) => sum + j.pending, 0),
    variant: 'warning' as StatusVariant,
    icon: markRaw(Clock),
  },
  {
    key: 'approved',
    label: '已通过',
    value: reviewJobs.value.reduce((sum, j) => sum + j.approved, 0),
    variant: 'success' as StatusVariant,
    icon: markRaw(CircleCheck),
  },
  {
    key: 'rejected',
    label: '已拒绝',
    value: reviewJobs.value.reduce((sum, j) => sum + j.rejected, 0),
    variant: 'danger' as StatusVariant,
    icon: markRaw(CircleClose),
  },
])

// === 数据加载 ===
const loadProjects = async (): Promise<ProjectOption[]> => {
  try {
    const res: any = await synthesisAPI.projects.list()
    const data = res?.data ?? res
    return Array.isArray(data) ? data : (data?.items ?? [])
  } catch (error) {
    console.error('加载项目列表失败:', error)
    return []
  }
}

const loadJobPending = async (jobId: string): Promise<{ pending: number; approved: number; rejected: number; total: number }> => {
  try {
    const res: any = await synthesisAPI.review.listPending(jobId)
    const data = res?.data ?? res
    // 兼容多种返回结构
    if (Array.isArray(data)) {
      const pending = data.length
      const approved = data.reduce((s: number, it: any) => s + (it.status === 'approved' ? 1 : 0), 0)
      const rejected = data.reduce((s: number, it: any) => s + (it.status === 'rejected' ? 1 : 0), 0)
      return { pending, approved, rejected, total: pending }
    }
    // 如果返回的是带统计信息的对象
    if (data && typeof data === 'object') {
      const pending = data.pending ?? data.total ?? data.items?.length ?? 0
      const approved = data.approved ?? 0
      const rejected = data.rejected ?? 0
      const total = data.total ?? (pending + approved + rejected)
      return { pending, approved, rejected, total }
    }
    return { pending: 0, approved: 0, rejected: 0, total: 0 }
  } catch (error: any) {
    // 404 表示该作业无审核项
    if (error?.response?.status === 404) {
      return { pending: 0, approved: 0, rejected: 0, total: 0 }
    }
    console.error('加载审核项失败:', error)
    return { pending: 0, approved: 0, rejected: 0, total: 0 }
  }
}

const loadAll = async () => {
  loading.value = true
  try {
    const [projectsData, jobsRes] = await Promise.all([
      loadProjects(),
      synthesisAPI.jobs.list() as Promise<any>,
    ])
    const projects = projectsData
    const jobsData: any = jobsRes?.data ?? jobsRes
    const jobs: any[] = Array.isArray(jobsData) ? jobsData : (jobsData?.items ?? [])

    // 只取启用了审核的作业
    const reviewEnabledJobs = jobs.filter(j => j.config?.enable_review)

    // 并发拉取每个作业的审核统计
    const rows = await Promise.all(
      reviewEnabledJobs.map(async (job) => {
        const stats = await loadJobPending(job.job_id || job.id)
        const project = projects.find((p) => p.id === job.project_id)
        return {
          id: job.job_id || job.id,
          project_id: job.project_id,
          projectName: project?.name || job.project_id,
          status: job.status as JobStatus,
          pending: stats.pending,
          approved: stats.approved,
          rejected: stats.rejected,
          total: stats.total,
        } as ReviewJobRow
      })
    )

    // 过滤掉没有审核项的作业
    reviewJobs.value = rows.filter(r => r.total > 0)
  } catch (error: any) {
    ElMessage.error('加载审核队列失败：' + (error?.message || '未知错误'))
  } finally {
    loading.value = false
  }
}

// === 操作 ===
const startReview = (jobId: string) => {
  router.push(`/synthesis/review/${jobId}`)
}

const goJobs = () => {
  router.push('/synthesis/jobs')
}

// === 工具方法 ===
const getJobStatusBadgeClass = (status: JobStatus): string => {
  const map: Record<JobStatus, string> = {
    running: 'status-badge--info',
    completed: 'status-badge--success',
    failed: 'status-badge--danger',
    paused: 'status-badge--warning',
    pending: 'status-badge--neutral',
  }
  return map[status] || 'status-badge--neutral'
}

const getJobStatusText = (status: JobStatus): string => {
  const map: Record<JobStatus, string> = {
    pending: '待处理',
    running: '运行中',
    completed: '已完成',
    failed: '失败',
    paused: '已暂停',
  }
  return map[status] || status
}

onMounted(() => {
  loadAll()
})
</script>

<style scoped lang="scss">
.review-list-page {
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

/* 汇总卡片 */
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-lg);
  margin-bottom: var(--space-xl);
}

.summary-card {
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

  &--neutral .summary-card__icon {
    background: var(--color-bg-alt);
    color: var(--color-text-secondary);
  }

  &--info .summary-card__icon {
    background: var(--color-info-bg);
    color: var(--color-info);
  }

  &--success .summary-card__icon {
    background: var(--color-success-bg);
    color: var(--color-success);
  }

  &--danger .summary-card__icon {
    background: var(--color-danger-bg);
    color: var(--color-danger);
  }

  &--warning .summary-card__icon {
    background: var(--color-warning-bg);
    color: var(--color-warning);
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

.job-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;

  &__id {
    font-family: var(--font-mono);
    font-size: var(--font-size-sm);
    font-weight: var(--font-weight-semibold);
    color: var(--color-text-primary);
  }

  &__project {
    font-size: var(--font-size-xs);
    color: var(--color-text-tertiary);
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

  &--warning {
    color: var(--color-warning);
  }

  &--muted {
    color: var(--color-text-tertiary);
  }
}

@media (max-width: 1024px) {
  .summary-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 640px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }
}
</style>
