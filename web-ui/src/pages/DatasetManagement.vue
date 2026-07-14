<template>
  <div class="page-container dataset-management-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <h1 class="page-title">数据集管理</h1>
        <p class="page-subtitle">上传CVAT数据集，管理导入数据，从数据集创建批量任务</p>
      </div>
      <div class="page-header__right">
        <el-button :icon="Refresh" @click="loadDatasets">刷新列表</el-button>
      </div>
    </div>

    <!-- 上传区 -->
    <el-card class="upload-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><UploadFilled /></el-icon>
          上传CVAT数据集
        </h2>
        <span class="section-hint">支持ZIP格式，包含images与标注文件</span>
      </div>

      <el-upload
        ref="uploadRef"
        drag
        action="#"
        :auto-upload="false"
        :on-change="handleFileChange"
        :on-remove="handleFileRemove"
        accept=".zip"
        :limit="1"
        :file-list="fileList"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">
          拖拽ZIP文件到此处或<em>点击上传</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">仅支持 .zip 格式的CVAT导出包</div>
        </template>
      </el-upload>

      <div class="upload-actions">
        <el-button
          type="primary"
          :loading="isUploading"
          :disabled="!selectedFile"
          @click="uploadDataset"
        >
          <el-icon><Upload /></el-icon>
          开始上传
        </el-button>
      </div>

      <el-alert
        v-if="uploadProgress"
        :title="uploadAlertTitle"
        :description="uploadAlertDesc"
        :type="uploadAlertType"
        :closable="uploadProgress.status !== 'processing'"
        show-icon
        class="upload-alert"
        @close="uploadProgress = null"
      />
    </el-card>

    <!-- 数据集列表 -->
    <div class="dataset-list-section">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><Files /></el-icon>
          已导入数据集
          <span class="section-count">共 {{ datasets.length }} 个</span>
        </h2>
      </div>

      <!-- 骨架屏 -->
      <div v-if="isLoading" class="dataset-grid">
        <div
          v-for="i in 3"
          :key="`sk-${i}`"
          class="skeleton-card skeleton-card--dataset"
        >
          <el-skeleton :rows="5" animated>
            <template #template>
              <el-skeleton-item variant="h3" style="width: 60%" />
              <el-skeleton-item variant="text" style="margin-top: 16px; width: 40%" />
              <div style="margin-top: 16px; display: flex; gap: 12px">
                <el-skeleton-item variant="text" style="width: 80px" />
                <el-skeleton-item variant="text" style="width: 80px" />
                <el-skeleton-item variant="text" style="width: 80px" />
              </div>
              <el-skeleton-item variant="text" style="margin-top: 20px; width: 100%" />
            </template>
          </el-skeleton>
        </div>
      </div>

      <!-- 空状态 -->
      <div v-else-if="datasets.length === 0" class="empty-state empty-state--card">
        <el-icon class="empty-state__icon"><FolderOpened /></el-icon>
        <div class="empty-state__title">暂无数据集</div>
        <div class="empty-state__description">
          上传CVAT导出的ZIP包，系统将自动解析图片与标注数据
        </div>
      </div>

      <!-- 数据集卡片网格 -->
      <div v-else class="dataset-grid">
        <div
          v-for="dataset in datasets"
          :key="dataset.dataset_id"
          class="dataset-card"
        >
          <div class="dataset-card__header">
            <h3 class="dataset-card__name" :title="dataset.name">{{ dataset.name }}</h3>
            <span class="status-badge" :class="getDatasetStatusBadge(dataset.status)">
              <span class="status-badge__dot"></span>
              {{ getDatasetStatusText(dataset.status) }}
            </span>
          </div>

          <div class="dataset-card__stats">
            <div class="stat-item">
              <el-icon class="stat-item__icon stat-item__icon--primary"><Picture /></el-icon>
              <div class="stat-item__body">
                <span class="stat-item__value">{{ dataset.total_images }}</span>
                <span class="stat-item__label">总图片</span>
              </div>
            </div>
            <div class="stat-item">
              <el-icon class="stat-item__icon stat-item__icon--success"><CircleCheckFilled /></el-icon>
              <div class="stat-item__body">
                <span class="stat-item__value">{{ dataset.valid_annotations }}</span>
                <span class="stat-item__label">有效标注</span>
              </div>
            </div>
            <div class="stat-item">
              <el-icon class="stat-item__icon stat-item__icon--danger"><CircleCloseFilled /></el-icon>
              <div class="stat-item__body">
                <span class="stat-item__value">{{ dataset.rejected_annotations }}</span>
                <span class="stat-item__label">拒绝标注</span>
              </div>
            </div>
          </div>

          <div class="dataset-card__time">
            <el-icon><Clock /></el-icon>
            {{ formatDate(dataset.created_at) }}
          </div>

          <div class="dataset-card__footer">
            <el-button text size="small" @click="viewDatasetDetail(dataset.dataset_id)">
              <el-icon><View /></el-icon>
              查看详情
            </el-button>
            <el-button text size="small" type="primary" @click="createBatchFromDataset(dataset.dataset_id)">
              <el-icon><Plus /></el-icon>
              创建批量任务
            </el-button>
          </div>
        </div>
      </div>
    </div>

    <!-- 批量任务结果 -->
    <el-card v-if="batchResult" class="result-card" shadow="never">
      <div class="section-header">
        <h2 class="section-title">
          <el-icon><CircleCheckFilled /></el-icon>
          批量任务创建结果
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
      <div class="result-actions">
        <el-button type="primary" @click="viewBatchProgress">
          <el-icon><DataLine /></el-icon>
          查看批量进度
        </el-button>
        <el-button @click="closeBatchResult">关闭</el-button>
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
          <el-button size="small" :icon="Refresh" @click="refreshBatchProgress">刷新</el-button>
          <el-button v-if="isPollingBatch" size="small" @click="stopPollingBatch">停止刷新</el-button>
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

      <div class="progress-bar-wrap">
        <div class="progress-segment-bar">
          <div
            class="progress-segment progress-segment--completed"
            :style="{ width: segmentWidth(batchProgress.progress.completed) }"
          ></div>
          <div
            class="progress-segment progress-segment--running"
            :style="{ width: segmentWidth(batchProgress.progress.running) }"
          ></div>
          <div
            class="progress-segment progress-segment--failed"
            :style="{ width: segmentWidth(batchProgress.progress.failed) }"
          ></div>
          <div
            class="progress-segment progress-segment--pending"
            :style="{ width: segmentWidth(batchProgress.progress.pending) }"
          ></div>
        </div>
        <span class="progress-percentage">{{ overallPercentage }}%</span>
      </div>
    </el-card>

    <!-- 数据集详情对话框 -->
    <el-dialog
      v-model="detailDialogVisible"
      title="数据集详情"
      width="640px"
    >
      <div v-loading="detailLoading">
        <el-descriptions v-if="selectedDataset" :column="1" border>
          <el-descriptions-item label="数据集名称">{{ selectedDataset.name }}</el-descriptions-item>
          <el-descriptions-item label="数据集ID">{{ selectedDataset.dataset_id }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <span class="status-badge" :class="getDatasetStatusBadge(selectedDataset.status)">
              <span class="status-badge__dot"></span>
              {{ getDatasetStatusText(selectedDataset.status) }}
            </span>
          </el-descriptions-item>
          <el-descriptions-item label="总图片数">{{ selectedDataset.total_images }}</el-descriptions-item>
          <el-descriptions-item label="有效标注">{{ selectedDataset.valid_annotations }}</el-descriptions-item>
          <el-descriptions-item label="拒绝标注">{{ selectedDataset.rejected_annotations }}</el-descriptions-item>
          <el-descriptions-item label="导入路径">
            <span class="mono-text">{{ selectedDataset.import_path }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatDate(selectedDataset.created_at) }}</el-descriptions-item>
        </el-descriptions>
      </div>
      <template #footer>
        <el-button @click="detailDialogVisible = false">关闭</el-button>
        <el-button
          v-if="selectedDataset"
          type="primary"
          @click="onDetailCreateBatch"
        >
          从此数据集创建批量任务
        </el-button>
      </template>
    </el-dialog>

    <!-- 批量任务创建对话框 -->
    <el-dialog
      v-model="batchCreateDialog"
      title="从数据集创建批量任务"
      width="560px"
      @closed="resetBatchForm"
    >
      <el-form :model="batchConfig" label-position="top">
        <el-form-item label="模板名称（可选）">
          <el-input
            v-model="batchConfig.template_name"
            placeholder="如果不指定，使用标注标签"
            clearable
          />
        </el-form-item>
        <el-form-item label="任务配置（JSON格式，可选）">
          <el-input
            v-model="batchConfigJson"
            type="textarea"
            :rows="5"
            placeholder='{"quality": "high"}'
            class="mono-input"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchCreateDialog = false">取消</el-button>
        <el-button type="primary" :loading="isCreatingBatch" @click="submitBatchCreate">
          确认创建
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import {
  Upload,
  UploadFilled,
  Refresh,
  Files,
  Picture,
  View,
  Plus,
  Clock,
  DataLine,
  FolderOpened,
  CircleCheckFilled,
  CircleCloseFilled,
} from '@element-plus/icons-vue'
import type { UploadFile, UploadInstance } from 'element-plus'
import { datasetAPI, taskAPI } from '@/services/api'
import { useApi } from '@/composables/useApi'
import type { BatchTaskCreateResponse, BatchTaskStatusResponse } from '@/types'

const { call, confirm } = useApi()

interface Dataset {
  dataset_id: string
  name: string
  total_images: number
  valid_annotations: number
  rejected_annotations: number
  status: string
  import_path: string
  created_at: string
}

// 数据集列表
const datasets = ref<Dataset[]>([])
const isLoading = ref(false)

// 上传相关
const uploadRef = ref<UploadInstance>()
const fileList = ref<UploadFile[]>([])
const selectedFile = ref<File | null>(null)
const isUploading = ref(false)
const uploadProgress = ref<{
  status: string
  import_id?: string
  dataset_id?: string
  error?: string
} | null>(null)

// 数据集详情
const detailDialogVisible = ref(false)
const detailLoading = ref(false)
const selectedDataset = ref<Dataset | null>(null)

// 批量任务创建
const batchCreateDialog = ref(false)
const selectedDatasetId = ref<string>('')
const batchConfig = ref<{ template_name: string; config: Record<string, any> }>({
  template_name: '',
  config: {}
})
const batchConfigJson = ref('')
const isCreatingBatch = ref(false)
const batchResult = ref<BatchTaskCreateResponse | null>(null)

// 批量进度
const batchProgress = ref<BatchTaskStatusResponse | null>(null)
const isPollingBatch = ref(false)
let pollingTimer: ReturnType<typeof setInterval> | null = null

// 加载数据集列表
const loadDatasets = async () => {
  isLoading.value = true
  const data = await call<{ datasets?: Dataset[] }>(() => datasetAPI.listDatasets())
  datasets.value = (data?.datasets as Dataset[]) || []
  isLoading.value = false
}

// 上传处理
const handleFileChange = (file: UploadFile) => {
  selectedFile.value = (file.raw as File) || null
  fileList.value = [file]
}

const handleFileRemove = () => {
  selectedFile.value = null
  fileList.value = []
}

const uploadDataset = async () => {
  if (!selectedFile.value) {
    await confirm('请先选择CVAT ZIP文件', '提示', 'info')
    return
  }

  isUploading.value = true
  const result = await call<{ status: string; import_id?: string }>(
    () => datasetAPI.importDataset(selectedFile.value as File),
    { successMsg: '数据集上传成功，正在后台解析...' }
  )
  isUploading.value = false

  if (result && result.import_id) {
    uploadProgress.value = result
    selectedFile.value = null
    fileList.value = []
    uploadRef.value?.clearFiles()
    // 启动轮询，解析完成后自动刷新列表
    startPollingImport(result.import_id)
  }
}

// 导入进度轮询
let importPollingTimer: ReturnType<typeof setInterval> | null = null
const isPollingImport = ref(false)

const refreshImportStatus = async (importId: string) => {
  try {
    const data = await datasetAPI.getImportStatus(importId)
    if (!data || !data.status) return

    if (data.status === 'completed') {
      uploadProgress.value = {
        status: 'completed',
        import_id: importId,
        dataset_id: data.dataset_id,
      }
      stopPollingImport()
      await loadDatasets()
    } else if (data.status === 'failed') {
      uploadProgress.value = {
        status: 'failed',
        import_id: importId,
        error: data.error || '解析过程中发生错误',
      }
      stopPollingImport()
    } else {
      uploadProgress.value = { status: 'processing', import_id: importId }
    }
  } catch {
    // 网络异常时静默忽略，下次轮询继续
  }
}

const startPollingImport = (importId: string) => {
  isPollingImport.value = true
  refreshImportStatus(importId)
  if (importPollingTimer) clearInterval(importPollingTimer)
  importPollingTimer = setInterval(() => {
    refreshImportStatus(importId)
  }, 2000)
}

const stopPollingImport = () => {
  isPollingImport.value = false
  if (importPollingTimer) {
    clearInterval(importPollingTimer)
    importPollingTimer = null
  }
}

// 数据集详情
const viewDatasetDetail = async (datasetId: string) => {
  detailDialogVisible.value = true
  detailLoading.value = true
  selectedDataset.value = null
  const data = await call<{ dataset?: Dataset }>(() => datasetAPI.getDataset(datasetId))
  selectedDataset.value = (data?.dataset as Dataset) || null
  detailLoading.value = false
}

const onDetailCreateBatch = () => {
  if (!selectedDataset.value) return
  detailDialogVisible.value = false
  createBatchFromDataset(selectedDataset.value.dataset_id)
}

// 批量任务创建
const createBatchFromDataset = (datasetId: string) => {
  selectedDatasetId.value = datasetId
  batchConfig.value = { template_name: '', config: {} }
  batchConfigJson.value = ''
  batchCreateDialog.value = true
}

const resetBatchForm = () => {
  batchConfig.value = { template_name: '', config: {} }
  batchConfigJson.value = ''
  selectedDatasetId.value = ''
}

const submitBatchCreate = async () => {
  if (!selectedDatasetId.value) return

  // 解析JSON配置
  if (batchConfigJson.value.trim()) {
    try {
      batchConfig.value.config = JSON.parse(batchConfigJson.value)
    } catch {
      await confirm('任务配置JSON格式错误，请检查后重试', '格式错误', 'error')
      return
    }
  }

  isCreatingBatch.value = true
  const result = await call<BatchTaskCreateResponse>(
    () => taskAPI.createBatchFromDataset(selectedDatasetId.value, {
      template_name: batchConfig.value.template_name || undefined,
      config: batchConfig.value.config
    }),
    { successMsg: '批量任务创建成功' }
  )
  isCreatingBatch.value = false

  if (result) {
    batchResult.value = result
    batchCreateDialog.value = false
  }
}

const closeBatchResult = () => {
  batchResult.value = null
}

// 批量进度
const viewBatchProgress = async () => {
  if (!batchResult.value) return
  await refreshBatchProgress()
  startPollingBatch()
}

const refreshBatchProgress = async () => {
  if (!batchResult.value) return
  const progress = await call<BatchTaskStatusResponse>(
    () => taskAPI.getBatchStatus(batchResult.value!.batch_id),
    { showError: false }
  )
  if (progress) {
    batchProgress.value = progress
    const finished = progress.progress.completed + progress.progress.failed
    if (finished >= progress.progress.total_tasks) {
      stopPollingBatch()
    }
  }
}

const startPollingBatch = () => {
  isPollingBatch.value = true
  if (pollingTimer) clearInterval(pollingTimer)
  pollingTimer = setInterval(() => {
    refreshBatchProgress()
  }, 5000)
}

const stopPollingBatch = () => {
  isPollingBatch.value = false
  if (pollingTimer) {
    clearInterval(pollingTimer)
    pollingTimer = null
  }
}

// 计算属性
const uploadAlertTitle = computed(() => {
  const s = uploadProgress.value?.status
  if (s === 'completed') return '数据集解析完成'
  if (s === 'failed') return '数据集解析失败'
  return '上传成功，正在后台解析...'
})

const uploadAlertDesc = computed(() => {
  const p = uploadProgress.value
  if (!p) return ''
  if (p.status === 'completed') {
    return p.dataset_id ? `数据集ID：${p.dataset_id}` : '数据集已就绪'
  }
  if (p.status === 'failed') {
    return p.error || '解析过程中发生错误'
  }
  return p.import_id ? `导入ID：${p.import_id}，正在后台解析...` : '正在后台解析...'
})

const uploadAlertType = computed<'success' | 'error' | 'info'>(() => {
  const s = uploadProgress.value?.status
  if (s === 'completed') return 'success'
  if (s === 'failed') return 'error'
  return 'info'
})

const overallPercentage = computed(() => {
  if (!batchProgress.value) return '0.0'
  const { completed, failed, total_tasks } = batchProgress.value.progress
  if (!total_tasks) return '0.0'
  return (((completed + failed) / total_tasks) * 100).toFixed(1)
})

const segmentWidth = (value: number) => {
  if (!batchProgress.value || !batchProgress.value.progress.total_tasks) return '0%'
  return `${(value / batchProgress.value.progress.total_tasks) * 100}%`
}

// 状态映射
const getDatasetStatusBadge = (status: string) => {
  const s = (status || '').toLowerCase()
  if (['completed', 'ready', 'active', 'parsed'].includes(s)) return 'status-badge--success'
  if (['processing', 'importing', 'pending', 'running'].includes(s)) return 'status-badge--warning'
  if (['failed', 'error'].includes(s)) return 'status-badge--danger'
  return 'status-badge--neutral'
}

const getDatasetStatusText = (status: string) => {
  const s = (status || '').toLowerCase()
  if (['completed', 'ready', 'parsed'].includes(s)) return '已完成'
  if (['processing', 'importing', 'running'].includes(s)) return '处理中'
  if (['pending'].includes(s)) return '等待中'
  if (['failed', 'error'].includes(s)) return '失败'
  if (['active'].includes(s)) return '活跃'
  return status || '未知'
}

const getBatchStatusBadge = (status: string) => {
  const s = (status || '').toLowerCase()
  if (['completed', 'success', 'done'].includes(s)) return 'status-badge--success'
  if (['running', 'processing', 'pending'].includes(s)) return 'status-badge--warning'
  if (['failed', 'error'].includes(s)) return 'status-badge--danger'
  return 'status-badge--info'
}

// 格式化日期
const formatDate = (dateString: string) => {
  if (!dateString) return '-'
  const date = new Date(dateString)
  return date.toLocaleString('zh-CN')
}

// 生命周期
onMounted(() => {
  loadDatasets()
})

onBeforeUnmount(() => {
  stopPollingBatch()
  stopPollingImport()
})
</script>

<style scoped lang="scss">
.dataset-management-page {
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

.section-hint {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
}

.section-count {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-normal);
  color: var(--color-text-tertiary);
  margin-left: var(--space-xs);
}

.section-header__actions {
  display: flex;
  gap: var(--space-sm);
}

.upload-card {
  margin-bottom: var(--space-xl);
}

.upload-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: var(--space-md);
}

.upload-alert {
  margin-top: var(--space-md);
}

.dataset-list-section {
  margin-bottom: var(--space-xl);
}

.dataset-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--space-lg);
}

.skeleton-card--dataset {
  padding: var(--space-xl);
  min-height: 200px;
}

.dataset-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
  transition: all var(--transition-base);
}

.dataset-card:hover {
  border-color: var(--color-primary-lighter);
  box-shadow: var(--shadow-lg);
  transform: translateY(-2px);
}

.dataset-card__header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-md);
}

.dataset-card__name {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
  min-width: 0;
}

.dataset-card__stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--space-sm);
  padding: var(--space-md) 0;
  border-top: 1px solid var(--color-border-light);
  border-bottom: 1px solid var(--color-border-light);
}

.stat-item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.stat-item__icon {
  font-size: 18px;
  padding: var(--space-sm);
  border-radius: var(--radius-md);
  flex-shrink: 0;
}

.stat-item__icon--primary {
  color: var(--color-primary);
  background-color: var(--color-primary-bg);
}

.stat-item__icon--success {
  color: var(--color-success);
  background-color: var(--color-success-bg);
}

.stat-item__icon--danger {
  color: var(--color-danger);
  background-color: var(--color-danger-bg);
}

.stat-item__body {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
  min-width: 0;
}

.stat-item__value {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
}

.stat-item__label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  margin-top: 2px;
}

.dataset-card__time {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.dataset-card__footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-xs);
  padding-top: var(--space-sm);
  border-top: 1px solid var(--color-border-light);
}

.empty-state--card {
  background-color: var(--color-surface);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-3xl) var(--space-xl);
}

.result-card,
.progress-card {
  margin-top: var(--space-xl);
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
  margin-bottom: var(--space-lg);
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

.progress-bar-wrap {
  display: flex;
  align-items: center;
  gap: var(--space-md);
}

.progress-segment-bar {
  flex: 1;
  height: 12px;
  background-color: var(--color-bg-alt);
  border-radius: var(--radius-full);
  overflow: hidden;
  display: flex;
}

.progress-segment {
  height: 100%;
  transition: width var(--transition-base);
}

.progress-segment--completed {
  background-color: var(--color-success);
}

.progress-segment--running {
  background-color: var(--color-warning);
}

.progress-segment--failed {
  background-color: var(--color-danger);
}

.progress-segment--pending {
  background-color: var(--color-text-disabled);
}

.progress-percentage {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  min-width: 48px;
  text-align: right;
}

.mono-text {
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  word-break: break-all;
}

:deep(.mono-input .el-textarea__inner) {
  font-family: var(--font-mono);
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
    align-items: stretch;
  }

  .dataset-grid {
    grid-template-columns: 1fr;
  }

  .progress-stats {
    grid-template-columns: repeat(2, 1fr);
  }

  .progress-bar-wrap {
    flex-direction: column;
    align-items: stretch;
  }

  .progress-percentage {
    text-align: center;
  }
}
</style>
