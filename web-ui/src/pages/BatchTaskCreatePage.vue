<template>
  <div class="page-container batch-task-create-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <h1 class="page-title">批量任务创建</h1>
        <p class="page-subtitle">从素材库随机选取背景和对象，批量创建合成任务</p>
      </div>
      <div class="page-header__right">
        <el-button :icon="RefreshLeft" @click="resetForm">重置表单</el-button>
      </div>
    </div>

    <!-- 基本信息 -->
    <el-card class="form-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><InfoFilled /></el-icon>
          基本信息
        </h2>
      </div>
      <el-form :model="formData" label-position="top">
        <div class="form-row">
          <el-form-item label="模板名称" required>
            <el-input
              v-model="formData.template_name"
              placeholder="例如：smoking"
              clearable
            />
          </el-form-item>
          <el-form-item label="批量任务数量" required>
            <el-input-number
              v-model="formData.batch_size"
              :min="1"
              :max="1000"
              :step="1"
              controls-position="right"
              class="full-width"
            />
            <span class="form-hint">1-1000张合成图</span>
          </el-form-item>
        </div>
      </el-form>
    </el-card>

    <!-- 背景素材选择 -->
    <el-card class="form-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><Picture /></el-icon>
          背景素材选择
        </h2>
      </div>
      <el-form :model="formData" label-position="top">
        <div class="form-row">
          <el-form-item label="背景素材分类" required>
            <el-select v-model="formData.background_category" class="full-width">
              <el-option label="室内背景" value="backgrounds_indoor" />
              <el-option label="室外背景" value="backgrounds_outdoor" />
            </el-select>
          </el-form-item>
          <el-form-item label="允许背景重复">
            <el-switch
              v-model="formData.allow_duplicate_backgrounds"
              active-text="允许"
              inactive-text="不允许"
              inline-prompt
            />
            <span class="form-hint">当背景数量不足时生效</span>
          </el-form-item>
        </div>
      </el-form>
    </el-card>

    <!-- 对象素材选择 -->
    <el-card class="form-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><Box /></el-icon>
          对象素材选择
        </h2>
        <el-button type="primary" plain :icon="Plus" @click="addObjectSelection">
          添加对象选择
        </el-button>
      </div>

      <div class="object-list">
        <el-card
          v-for="(selection, index) in formData.object_selections"
          :key="index"
          class="object-item-card"
          shadow="never"
        >
          <div class="object-item-header">
            <span class="object-item-index">对象选择 {{ index + 1 }}</span>
            <el-button
              v-if="formData.object_selections.length > 1"
              text
              type="danger"
              size="small"
              :icon="Delete"
              @click="removeObjectSelection(index)"
            >
              删除
            </el-button>
          </div>
          <div class="form-row form-row--3">
            <el-form-item label="对象分类" required>
              <el-select v-model="selection.category" class="full-width">
                <el-option label="吸烟对象" value="smoking_objects" />
                <el-option label="火焰对象" value="fire_objects" />
              </el-select>
            </el-form-item>
            <el-form-item label="选取数量" required>
              <el-input-number
                v-model="selection.count"
                :min="1"
                :step="1"
                controls-position="right"
                class="full-width"
              />
            </el-form-item>
            <el-form-item label="允许重复">
              <el-switch
                v-model="selection.allow_duplicates"
                active-text="允许"
                inactive-text="不允许"
                inline-prompt
              />
            </el-form-item>
          </div>
        </el-card>
      </div>
    </el-card>

    <!-- 高级配置 -->
    <el-card class="form-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><Setting /></el-icon>
          高级配置（可选）
        </h2>
      </div>
      <el-form label-position="top">
        <el-form-item label="任务配置（JSON格式）">
          <el-input
            v-model="configJson"
            type="textarea"
            :rows="5"
            placeholder='{"quality": "high", "resolution": "1080p"}'
            class="mono-input"
          />
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 提交按钮区 -->
    <div class="submit-bar">
      <el-button
        type="primary"
        size="large"
        :loading="isSubmitting"
        @click="createBatchTasks"
      >
        <el-icon><Check /></el-icon>
        开始批量创建
      </el-button>
    </div>

    <!-- 创建结果 -->
    <el-card v-if="batchResult" class="result-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><CircleCheckFilled /></el-icon>
          创建结果
        </h2>
      </div>
      <el-descriptions :column="3" border>
        <el-descriptions-item label="批量任务ID">{{ batchResult.batch_id }}</el-descriptions-item>
        <el-descriptions-item label="总任务数">{{ batchResult.total_tasks }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <span class="status-badge" :class="getBatchStatusBadge(batchResult.status)">
            <span class="status-badge__dot"></span>
            {{ batchResult.status }}
          </span>
        </el-descriptions-item>
      </el-descriptions>
      <div class="task-ids-wrap">
        <span class="task-ids-label">任务ID列表：</span>
        <div class="task-ids-list">
          <el-tag
            v-for="taskId in batchResult.task_ids"
            :key="taskId"
            type="primary"
            effect="plain"
            class="task-id-tag"
          >
            {{ taskId }}
          </el-tag>
        </div>
      </div>
      <div class="result-actions">
        <el-button type="primary" @click="viewBatchProgress">
          <el-icon><DataLine /></el-icon>
          查看批量进度
        </el-button>
      </div>
    </el-card>

    <!-- 批量任务进度 -->
    <el-card v-if="batchProgress" class="progress-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><DataLine /></el-icon>
          批量任务进度
        </h2>
        <div class="section-header__actions">
          <el-button size="small" :icon="Refresh" @click="refreshProgress">刷新</el-button>
          <el-button v-if="isPolling" size="small" @click="stopPolling">停止刷新</el-button>
        </div>
      </div>

      <div class="progress-stats">
        <div class="progress-stat progress-stat--total">
          <span class="progress-stat__value">{{ batchProgress.progress.total_tasks }}</span>
          <span class="progress-stat__label">总任务</span>
        </div>
        <div class="progress-stat progress-stat--completed">
          <span class="progress-stat__value">{{ batchProgress.progress.completed }}</span>
          <span class="progress-stat__label">已完成</span>
        </div>
        <div class="progress-stat progress-stat--running">
          <span class="progress-stat__value">{{ batchProgress.progress.running }}</span>
          <span class="progress-stat__label">运行中</span>
        </div>
        <div class="progress-stat progress-stat--pending">
          <span class="progress-stat__value">{{ batchProgress.progress.pending }}</span>
          <span class="progress-stat__label">等待中</span>
        </div>
        <div class="progress-stat progress-stat--failed">
          <span class="progress-stat__value">{{ batchProgress.progress.failed }}</span>
          <span class="progress-stat__label">失败</span>
        </div>
      </div>

      <div class="progress-extra-stats">
        <div v-if="batchProgress.progress.success_rate != null" class="extra-stat">
          <span class="extra-stat__label">成功率</span>
          <span class="extra-stat__value">{{ batchProgress.progress.success_rate.toFixed(2) }}%</span>
        </div>
        <div v-if="batchProgress.progress.avg_duration_seconds != null" class="extra-stat">
          <span class="extra-stat__label">平均时长</span>
          <span class="extra-stat__value">{{ batchProgress.progress.avg_duration_seconds.toFixed(2) }} 秒</span>
        </div>
      </div>

      <div class="progress-bar-section">
        <div class="progress-bar-header">
          <span>整体完成进度</span>
          <span class="progress-percentage">{{ overallPercentage }}%</span>
        </div>
        <el-progress
          :percentage="overallPercentageNum"
          :color="progressColors"
          :stroke-width="12"
          :show-text="false"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onBeforeUnmount } from 'vue'
import {
  InfoFilled,
  Picture,
  Box,
  Setting,
  Plus,
  Delete,
  Check,
  Refresh,
  RefreshLeft,
  DataLine,
  CircleCheckFilled,
} from '@element-plus/icons-vue'
import { taskAPI } from '@/services/api'
import { useApi } from '@/composables/useApi'
import type {
  BatchTaskCreateRequest,
  BatchTaskCreateResponse,
  BatchTaskStatusResponse
} from '@/types'

const { call, confirm } = useApi()

// 表单数据
const formData = ref<BatchTaskCreateRequest>({
  template_name: 'smoking',
  batch_size: 100,
  background_category: 'backgrounds_indoor',
  object_selections: [
    {
      category: 'smoking_objects',
      count: 1,
      allow_duplicates: false
    }
  ],
  config: {},
  allow_duplicate_backgrounds: false
})

// JSON配置字符串
const configJson = ref<string>('')

// 提交状态
const isSubmitting = ref(false)

// 批量任务结果
const batchResult = ref<BatchTaskCreateResponse | null>(null)

// 批量任务进度
const batchProgress = ref<BatchTaskStatusResponse | null>(null)

// 进度轮询
const isPolling = ref(false)
let pollingTimer: ReturnType<typeof setInterval> | null = null

// el-progress 多段颜色（按完成率变色）
const progressColors = [
  { color: '#EF4444', percentage: 30 },
  { color: '#F59E0B', percentage: 70 },
  { color: '#10B981', percentage: 100 }
]

// 对象选择操作
const addObjectSelection = () => {
  formData.value.object_selections.push({
    category: 'smoking_objects',
    count: 1,
    allow_duplicates: false
  })
}

const removeObjectSelection = (index: number) => {
  formData.value.object_selections.splice(index, 1)
}

// 重置表单
const resetForm = async () => {
  const ok = await confirm('确认重置表单？当前填写的内容将被清空。', '重置表单')
  if (!ok) return
  formData.value = {
    template_name: 'smoking',
    batch_size: 100,
    background_category: 'backgrounds_indoor',
    object_selections: [
      {
        category: 'smoking_objects',
        count: 1,
        allow_duplicates: false
      }
    ],
    config: {},
    allow_duplicate_backgrounds: false
  }
  configJson.value = ''
  batchResult.value = null
  batchProgress.value = null
  stopPolling()
}

// 创建批量任务
const createBatchTasks = async () => {
  if (!formData.value.template_name.trim()) {
    await confirm('请填写模板名称', '提示', 'info')
    return
  }

  isSubmitting.value = true

  // 解析JSON配置
  if (configJson.value.trim()) {
    try {
      formData.value.config = JSON.parse(configJson.value)
    } catch {
      isSubmitting.value = false
      await confirm('任务配置JSON格式错误，请检查后重试', '格式错误', 'error')
      return
    }
  }

  const result = await call<BatchTaskCreateResponse>(
    () => taskAPI.createBatch(formData.value),
    { successMsg: `批量任务创建成功！共${formData.value.batch_size}个任务` }
  )
  isSubmitting.value = false

  if (result) {
    batchResult.value = result
    batchProgress.value = null
  }
}

// 查看批量进度
const viewBatchProgress = async () => {
  if (!batchResult.value) return
  await refreshProgress()
  startPolling()
}

// 刷新进度
const refreshProgress = async () => {
  if (!batchResult.value) return
  const progress = await call<BatchTaskStatusResponse>(
    () => taskAPI.getBatchStatus(batchResult.value!.batch_id),
    { showError: false }
  )
  if (progress) {
    batchProgress.value = progress
    const finished = progress.progress.completed + progress.progress.failed
    if (finished >= progress.progress.total_tasks) {
      stopPolling()
    }
  }
}

// 开始轮询
const startPolling = () => {
  isPolling.value = true
  if (pollingTimer) clearInterval(pollingTimer)
  pollingTimer = setInterval(() => {
    refreshProgress()
  }, 5000)
}

// 停止轮询
const stopPolling = () => {
  isPolling.value = false
  if (pollingTimer) {
    clearInterval(pollingTimer)
    pollingTimer = null
  }
}

// 计算属性
const overallPercentage = computed(() => {
  if (!batchProgress.value) return '0.0'
  const { completed, failed, total_tasks } = batchProgress.value.progress
  if (!total_tasks) return '0.0'
  return (((completed + failed) / total_tasks) * 100).toFixed(1)
})

const overallPercentageNum = computed(() => {
  return Math.min(100, Math.max(0, parseFloat(overallPercentage.value)))
})

// 状态映射
const getBatchStatusBadge = (status: string) => {
  const s = (status || '').toLowerCase()
  if (['completed', 'success', 'done'].includes(s)) return 'status-badge--success'
  if (['running', 'processing', 'pending'].includes(s)) return 'status-badge--warning'
  if (['failed', 'error'].includes(s)) return 'status-badge--danger'
  return 'status-badge--info'
}

onBeforeUnmount(() => {
  stopPolling()
})
</script>

<style scoped lang="scss">
.batch-task-create-page {
  padding: var(--space-xl);
  max-width: 960px;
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

.page-title {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-xs);
  line-height: 1.3;
}

.page-subtitle {
  font-size: var(--font-size-base);
  color: var(--color-text-secondary);
}

.page-header__right {
  flex-shrink: 0;
}

.form-card {
  margin-bottom: var(--space-lg);
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-lg);
  gap: var(--space-md);
  flex-wrap: wrap;
}

.section-title {
  display: inline-flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0;
}

.section-header__actions {
  display: flex;
  gap: var(--space-sm);
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-lg);
  align-items: start;
}

.form-row--3 {
  grid-template-columns: 1fr 1fr 1fr;
}

.full-width {
  width: 100%;
}

.form-hint {
  display: inline-block;
  margin-left: var(--space-sm);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.object-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.object-item-card {
  background-color: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

:deep(.object-item-card .el-card__body) {
  padding: var(--space-lg);
}

.object-item-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-md);
}

.object-item-index {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-primary);
}

.submit-bar {
  display: flex;
  justify-content: center;
  padding: var(--space-lg) 0;
  margin-bottom: var(--space-lg);
}

.submit-bar .el-button--large {
  min-width: 220px;
}

.result-card,
.progress-card {
  margin-top: var(--space-lg);
}

.task-ids-wrap {
  margin-top: var(--space-lg);
}

.task-ids-label {
  display: block;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-sm);
}

.task-ids-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.task-id-tag {
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
}

.result-actions {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-lg);
  justify-content: flex-end;
}

.progress-stats {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: var(--space-md);
  margin-bottom: var(--space-md);
}

.progress-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--space-md);
  border-radius: var(--radius-md);
  background-color: var(--color-bg-alt);
  border: 1px solid var(--color-border-light);
}

.progress-stat__value {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  line-height: 1.2;
}

.progress-stat__label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  margin-top: var(--space-xs);
}

.progress-stat--total .progress-stat__value {
  color: var(--color-primary);
}

.progress-stat--completed .progress-stat__value {
  color: var(--color-success);
}

.progress-stat--running .progress-stat__value {
  color: var(--color-warning);
}

.progress-stat--failed .progress-stat__value {
  color: var(--color-danger);
}

.progress-stat--pending .progress-stat__value {
  color: var(--color-text-tertiary);
}

.progress-extra-stats {
  display: flex;
  gap: var(--space-xl);
  padding: var(--space-md) 0;
  margin-bottom: var(--space-md);
  border-top: 1px solid var(--color-border-light);
  border-bottom: 1px solid var(--color-border-light);
}

.extra-stat {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
}

.extra-stat__label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.extra-stat__value {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.progress-bar-section {
  margin-top: var(--space-sm);
}

.progress-bar-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-sm);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.progress-percentage {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

:deep(.mono-input .el-textarea__inner) {
  font-family: var(--font-mono);
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
    align-items: stretch;
  }

  .form-row,
  .form-row--3 {
    grid-template-columns: 1fr;
  }

  .progress-stats {
    grid-template-columns: repeat(2, 1fr);
  }

  .progress-extra-stats {
    flex-direction: column;
    gap: var(--space-sm);
  }

  .submit-bar .el-button--large {
    width: 100%;
  }
}
</style>
