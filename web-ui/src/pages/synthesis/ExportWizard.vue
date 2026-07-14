<template>
  <div class="export-wizard-page">
    <!-- 顶部栏 -->
    <header class="wizard-header">
      <el-button text :icon="ArrowLeft" @click="goBack" class="back-btn">返回</el-button>
      <div class="header-center">
        <h1 class="header-title">数据集导出</h1>
        <span class="header-sub" v-if="projectName">{{ projectName }}</span>
      </div>
      <div class="header-right">
        <el-select
          v-if="jobs.length > 0"
          v-model="selectedJobId"
          placeholder="选择作业"
          size="small"
          class="job-select"
          @change="onJobChange"
        >
          <el-option
            v-for="job in jobs"
            :key="job.job_id || job.id"
            :label="formatJobLabel(job)"
            :value="job.job_id || job.id"
          />
        </el-select>
      </div>
    </header>

    <!-- 步骤条 -->
    <div class="wizard-steps">
      <el-steps :active="activeStep" finish-status="success" align-center>
        <el-step title="选择格式" description="导出格式" />
        <el-step title="划分比例" description="训练/验证/测试" />
        <el-step title="版本信息" description="标签与描述" />
        <el-step title="导出" description="执行导出" />
      </el-steps>
    </div>

    <!-- 步骤内容 -->
    <div class="wizard-body">
      <!-- Step 1: 选择格式 -->
      <section v-show="activeStep === 0" class="step-panel">
        <div class="step-panel__head">
          <h2 class="step-panel__title">选择导出格式</h2>
          <p class="step-panel__desc">支持同时导出多种格式，至少选择一种</p>
        </div>

        <div class="format-grid">
          <div
            v-for="fmt in formatOptions"
            :key="fmt.value"
            class="format-card"
            :class="{ 'format-card--selected': selectedFormats.includes(fmt.value) }"
            @click="toggleFormat(fmt.value)"
          >
            <div class="format-card__header">
              <span class="format-card__name">{{ fmt.label }}</span>
              <el-icon
                v-if="selectedFormats.includes(fmt.value)"
                class="format-card__check"
              >
                <CircleCheckFilled />
              </el-icon>
            </div>
            <p class="format-card__desc">{{ fmt.description }}</p>
            <span class="format-card__tag" v-if="fmt.tag">{{ fmt.tag }}</span>
          </div>
        </div>

        <div class="step-actions">
          <span class="step-actions__hint">
            已选 <strong>{{ selectedFormats.length }}</strong> 种格式
          </span>
          <el-button
            type="primary"
            :disabled="selectedFormats.length === 0"
            @click="nextStep"
          >下一步<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
        </div>
      </section>

      <!-- Step 2: 划分比例 -->
      <section v-show="activeStep === 1" class="step-panel">
        <div class="step-panel__head">
          <h2 class="step-panel__title">划分数据集比例</h2>
          <p class="step-panel__desc">
            调整训练集/验证集/测试集比例，三者之和需为 100%
            <span v-if="totalImages > 0">· 总图片数：<strong>{{ totalImages }}</strong></span>
          </p>
        </div>

        <div class="split-area">
          <div class="split-row" v-for="sp in splitRows" :key="sp.key">
            <div class="split-row__head">
              <span class="split-row__label">
                <span class="split-row__dot" :style="{ backgroundColor: sp.color }"></span>
                {{ sp.label }}
              </span>
              <span class="split-row__pct">{{ split[sp.key] }}%</span>
            </div>
            <el-slider
              v-model="split[sp.key]"
              :min="0"
              :max="100"
              :step="1"
              :show-tooltip="false"
            />
            <div class="split-row__count">{{ splitCount(sp.key) }} 张</div>
          </div>

          <div class="split-summary">
            <div class="split-summary__bar">
              <div
                v-for="sp in splitRows"
                :key="sp.key"
                class="split-summary__seg"
                :style="{ width: split[sp.key] + '%', backgroundColor: sp.color }"
              ></div>
            </div>
            <div class="split-summary__labels">
              <span v-for="sp in splitRows" :key="sp.key" class="split-summary__label">
                <span class="split-summary__dot" :style="{ backgroundColor: sp.color }"></span>
                {{ sp.label }} {{ split[sp.key] }}%
              </span>
            </div>
          </div>

          <el-alert
            v-if="splitSum !== 100"
            title="三者之和必须等于 100%"
            :description="`当前总和：${splitSum}%`"
            type="error"
            :closable="false"
            show-icon
          />
        </div>

        <div class="step-actions">
          <el-button :icon="ArrowLeft" @click="prevStep">上一步</el-button>
          <el-button
            type="primary"
            :disabled="splitSum !== 100"
            @click="nextStep"
          >下一步<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
        </div>
      </section>

      <!-- Step 3: 版本信息 -->
      <section v-show="activeStep === 2" class="step-panel">
        <div class="step-panel__head">
          <h2 class="step-panel__title">版本信息</h2>
          <p class="step-panel__desc">为本次导出标记版本号，便于追踪</p>
        </div>

        <el-form label-position="top" class="version-form">
          <el-form-item label="版本标签">
            <el-input
              v-model="versionTag"
              placeholder="例如：v1.0.0"
              clearable
            />
          </el-form-item>
          <el-form-item label="描述">
            <el-input
              v-model="versionDesc"
              type="textarea"
              :rows="3"
              placeholder="本次导出的说明（可选）"
              resize="none"
            />
          </el-form-item>
        </el-form>

        <!-- 配置预览 -->
        <div class="config-preview">
          <div class="config-preview__title">导出配置预览</div>
          <div class="config-preview__grid">
            <div class="config-preview__item">
              <span class="config-preview__k">导出格式</span>
              <span class="config-preview__v">
                <el-tag
                  v-for="f in selectedFormats"
                  :key="f"
                  size="small"
                  class="config-tag"
                >{{ f.toUpperCase() }}</el-tag>
              </span>
            </div>
            <div class="config-preview__item">
              <span class="config-preview__k">训练集</span>
              <span class="config-preview__v">{{ split.train }}% ({{ splitCount('train') }} 张)</span>
            </div>
            <div class="config-preview__item">
              <span class="config-preview__k">验证集</span>
              <span class="config-preview__v">{{ split.val }}% ({{ splitCount('val') }} 张)</span>
            </div>
            <div class="config-preview__item">
              <span class="config-preview__k">测试集</span>
              <span class="config-preview__v">{{ split.test }}% ({{ splitCount('test') }} 张)</span>
            </div>
            <div class="config-preview__item">
              <span class="config-preview__k">总图片数</span>
              <span class="config-preview__v">{{ totalImages }} 张</span>
            </div>
          </div>
        </div>

        <div class="step-actions">
          <el-button :icon="ArrowLeft" @click="prevStep">上一步</el-button>
          <el-button
            type="primary"
            :disabled="!selectedJobId"
            @click="goExport"
          >开始导出<el-icon class="el-icon--right"><Download /></el-icon></el-button>
        </div>
      </section>

      <!-- Step 4: 导出中/完成 -->
      <section v-show="activeStep === 3" class="step-panel">
        <div class="step-panel__head">
          <h2 class="step-panel__title">
            {{ exportDone ? '导出完成' : '正在导出...' }}
          </h2>
          <p class="step-panel__desc" v-if="!exportDone">请稍候，正在生成数据集</p>
        </div>

        <!-- 进度区 -->
        <div class="export-progress">
          <el-progress
            :percentage="exportPercent"
            :status="exportDone ? 'success' : undefined"
            :stroke-width="14"
            :text-inside="true"
          />

          <ul class="format-status-list">
            <li
              v-for="fmt in selectedFormats"
              :key="fmt"
              class="format-status"
              :class="{
                'format-status--done': formatStatus[fmt] === 'done',
                'format-status--running': formatStatus[fmt] === 'running',
              }"
            >
              <el-icon class="format-status__icon">
                <CircleCheckFilled v-if="formatStatus[fmt] === 'done'" />
                <Loading v-else-if="formatStatus[fmt] === 'running'" />
                <Document v-else />
              </el-icon>
              <span class="format-status__name">{{ fmt.toUpperCase() }} 格式</span>
              <span class="format-status__state">
                {{ formatStatusText(fmt) }}
              </span>
            </li>
          </ul>
        </div>

        <!-- 导出结果 -->
        <div v-if="exportDone && exportResult" class="export-result">
          <div class="result-row">
            <span class="result-row__k">导出路径</span>
            <code class="result-row__v">{{ exportPath }}</code>
          </div>
          <div class="result-row">
            <span class="result-row__k">版本标签</span>
            <span class="result-row__v">{{ exportResult.version_tag || versionTag || '-' }}</span>
          </div>
          <div class="result-row">
            <span class="result-row__k">总图片数</span>
            <span class="result-row__v">{{ exportResult.total_images ?? totalImages }}</span>
          </div>
        </div>

        <div class="step-actions">
          <el-button
            v-if="exportDone"
            type="primary"
            :icon="Check"
            @click="goBack"
          >完成</el-button>
          <el-button
            v-if="exportDone"
            @click="resetWizard"
          >再次导出</el-button>
        </div>
      </section>
    </div>

    <!-- 历史版本 -->
    <div class="versions-section">
      <div class="versions-section__head">
        <h2 class="versions-section__title">历史版本</h2>
        <el-button :icon="Refresh" text @click="loadVersions">刷新</el-button>
      </div>
      <el-table :data="versions" v-loading="loadingVersions" stripe>
        <el-table-column label="版本" width="140">
          <template #default="{ row }">
            <span class="version-cell">{{ row.version_tag || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="total_images" label="图片数" width="100" align="center">
          <template #default="{ row }">
            {{ row.total_images ?? 0 }}
          </template>
        </el-table-column>
        <el-table-column label="格式" min-width="180">
          <template #default="{ row }">
            <el-tag
              v-for="f in (row.export_formats || [])"
              :key="f"
              size="small"
              class="format-tag"
            >{{ f.toUpperCase() }}</el-tag>
            <span v-if="!row.export_formats || row.export_formats.length === 0">-</span>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="180">
          <template #default="{ row }">
            {{ formatDate(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column prop="file_path" label="路径" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="path-cell">{{ row.file_path || '-' }}</span>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft,
  ArrowRight,
  Refresh,
  Download,
  Check,
  CircleCheckFilled,
  Loading,
  Document,
} from '@element-plus/icons-vue'
import { synthesisAPI } from '@/services/api'
import type { DatasetVersion, ExportResult } from '@/types/synthesis'

const route = useRoute()
const router = useRouter()
const projectId = route.params.projectId as string

const activeStep = ref(0)

// Step 1: 格式选择
const formatOptions = [
  { value: 'yolo', label: 'YOLO', description: '目标检测最常用格式，适合 YOLO 系列模型训练', tag: '最常用' },
  { value: 'coco', label: 'COCO', description: '学术研究标准格式，支持多种标注类型', tag: '学术研究' },
  { value: 'cvat', label: 'CVAT', description: 'CVAT 标注工具原生格式，便于二次标注', tag: '标注工具' },
  { value: 'voc', label: 'VOC', description: 'PASCAL VOC 经典 XML 格式', tag: '经典格式' },
]
const selectedFormats = ref<string[]>(['yolo'])

const toggleFormat = (value: string) => {
  const idx = selectedFormats.value.indexOf(value)
  if (idx >= 0) {
    selectedFormats.value.splice(idx, 1)
  } else {
    selectedFormats.value.push(value)
  }
}

// Step 2: 划分比例
const split = reactive({
  train: 70,
  val: 20,
  test: 10,
})
const splitRows = [
  { key: 'train' as const, label: '训练集', color: '#4F46E5' },
  { key: 'val' as const, label: '验证集', color: '#10B981' },
  { key: 'test' as const, label: '测试集', color: '#F59E0B' },
]
const splitSum = computed(() => split.train + split.val + split.test)

const splitCount = (key: 'train' | 'val' | 'test'): number => {
  if (totalImages.value === 0 || splitSum.value === 0) return 0
  return Math.round((split[key] / 100) * totalImages.value)
}

// 作业与总图片数（用 any 以兼容 job_id / id 字段差异）
const jobs = ref<any[]>([])
const selectedJobId = ref<string>('')
const jobProgress = ref<{ completed?: number; total?: number }>({})

const totalImages = computed(() => jobProgress.value.completed ?? 0)

const projectName = ref('')

const formatJobLabel = (job: any): string => {
  const id = job.job_id || job.id
  const status = job.status || '-'
  const completed = job.completed ?? jobProgress.value.completed ?? 0
  return `${id?.slice(0, 8)}... · ${status} · ${completed} 张`
}

const loadJobs = async () => {
  try {
    const res: any = await synthesisAPI.jobs.list(projectId)
    const data = res?.data ?? res
    const list = Array.isArray(data) ? data : (data?.items ?? [])
    jobs.value = list
    // 自动选择最新已完成的作业，否则选最新作业
    if (jobs.value.length > 0 && !selectedJobId.value) {
      const completed = jobs.value.find((j: any) => j.status === 'completed')
      const target = completed || jobs.value[0]
      selectedJobId.value = target?.job_id || target?.id || ''
      await loadJobProgress()
    }
  } catch (error) {
    console.error('加载作业列表失败:', error)
  }
}

const loadJobProgress = async () => {
  if (!selectedJobId.value) {
    jobProgress.value = {}
    return
  }
  try {
    const res: any = await synthesisAPI.jobs.getProgress(selectedJobId.value)
    jobProgress.value = res?.data ?? res ?? {}
  } catch (error) {
    console.error('加载作业进度失败:', error)
    jobProgress.value = {}
  }
}

const onJobChange = async () => {
  await loadJobProgress()
}

// Step 3: 版本信息
const versionTag = ref('v1.0')
const versionDesc = ref('')

// Step 4: 导出
const exporting = ref(false)
const exportDone = ref(false)
const exportResult = ref<ExportResult | null>(null)
const formatStatus = reactive<Record<string, 'pending' | 'running' | 'done'>>({})

// 导出路径（兼容 output_dir / file_path 两种返回字段）
const exportPath = computed(() => {
  const r = exportResult.value as any
  return r?.output_dir || r?.file_path || '-'
})

let progressTimer: number | null = null

const exportPercent = computed(() => {
  const total = selectedFormats.value.length
  if (total === 0) return 0
  const done = selectedFormats.value.filter(f => formatStatus[f] === 'done').length
  return Math.round((done / total) * 100)
})

const formatStatusText = (fmt: string): string => {
  const s = formatStatus[fmt]
  if (s === 'done') return '已完成'
  if (s === 'running') return '导出中...'
  return '等待中'
}

const goExport = () => {
  activeStep.value = 3
  handleExport()
}

const handleExport = async () => {
  if (!selectedJobId.value) {
    ElMessage.warning('请选择要导出的作业')
    return
  }
  // 初始化格式状态
  selectedFormats.value.forEach(f => {
    formatStatus[f] = 'pending'
  })
  exporting.value = true
  exportDone.value = false
  exportResult.value = null

  try {
    const res: any = await synthesisAPI.export.create({
      project_id: projectId,
      job_id: selectedJobId.value,
      formats: selectedFormats.value,
      split_config: { ...split },
      version_tag: versionTag.value || undefined,
    })
    exportResult.value = (res?.data ?? res) as ExportResult

    // 依次标记每个格式完成，营造进度感
    await markFormatsSequentially()

    exportDone.value = true
    ElMessage.success('导出成功')
    await loadVersions()
  } catch (error: any) {
    ElMessage.error('导出失败：' + (error?.response?.data?.detail || error?.message || '未知错误'))
    // 失败时将所有 pending 状态保持，不标记 done
  } finally {
    exporting.value = false
  }
}

const markFormatsSequentially = (): Promise<void> => {
  return new Promise((resolve) => {
    const formats = [...selectedFormats.value]
    let i = 0
    const step = () => {
      if (i >= formats.length) {
        resolve()
        return
      }
      formatStatus[formats[i]] = 'running'
      progressTimer = window.setTimeout(() => {
        formatStatus[formats[i]] = 'done'
        i++
        step()
      }, 400)
    }
    step()
  })
}

const resetWizard = () => {
  activeStep.value = 0
  selectedFormats.value = ['yolo']
  split.train = 70
  split.val = 20
  split.test = 10
  versionTag.value = 'v1.0'
  versionDesc.value = ''
  exportResult.value = null
  exportDone.value = false
  exporting.value = false
  Object.keys(formatStatus).forEach(k => delete formatStatus[k])
}

// 历史版本
const versions = ref<DatasetVersion[]>([])
const loadingVersions = ref(false)

const loadVersions = async () => {
  loadingVersions.value = true
  try {
    const res: any = await synthesisAPI.export.listVersions(projectId)
    const data = res?.data ?? res
    versions.value = (Array.isArray(data) ? data : (data?.items ?? [])) as DatasetVersion[]
  } catch (error: any) {
    console.error('加载版本失败:', error)
  } finally {
    loadingVersions.value = false
  }
}

// 加载项目名
const loadProject = async () => {
  try {
    const res: any = await synthesisAPI.projects.get(projectId)
    const p = res?.data ?? res
    projectName.value = p?.name || ''
  } catch (error) {
    console.error('加载项目失败:', error)
  }
}

const nextStep = () => {
  if (activeStep.value < 3) activeStep.value++
}

const prevStep = () => {
  if (activeStep.value > 0) activeStep.value--
}

const goBack = () => {
  router.push(`/synthesis/projects/${projectId}`)
}

const formatDate = (dateString: string) => {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleString('zh-CN')
}

onMounted(async () => {
  await Promise.all([loadProject(), loadJobs(), loadVersions()])
})

onBeforeUnmount(() => {
  if (progressTimer) {
    clearTimeout(progressTimer)
    progressTimer = null
  }
})
</script>

<style scoped>
.export-wizard-page {
  max-width: var(--content-max-width);
  margin: 0 auto;
  padding: var(--space-lg) var(--space-xl) var(--space-2xl);
}

/* === 顶部栏 === */
.wizard-header {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding-bottom: var(--space-md);
  border-bottom: 1px solid var(--color-border);
  margin-bottom: var(--space-xl);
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

.job-select {
  width: 280px;
}

/* === 步骤条 === */
.wizard-steps {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl) var(--space-2xl);
  margin-bottom: var(--space-lg);
  box-shadow: var(--shadow-xs);
}

/* === 步骤面板 === */
.wizard-body {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-2xl);
  margin-bottom: var(--space-xl);
  box-shadow: var(--shadow-xs);
  min-height: 360px;
}

.step-panel__head {
  margin-bottom: var(--space-xl);
}

.step-panel__title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0 0 var(--space-xs);
}

.step-panel__desc {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.step-panel__desc strong {
  color: var(--color-primary);
  font-weight: var(--font-weight-semibold);
}

/* === 格式卡片 === */
.format-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--space-lg);
  margin-bottom: var(--space-xl);
}

.format-card {
  position: relative;
  padding: var(--space-lg);
  background: var(--color-surface);
  border: 2px solid var(--color-border);
  border-radius: var(--radius-lg);
  cursor: pointer;
  transition: all var(--transition-fast);
  user-select: none;
}

.format-card:hover {
  border-color: var(--color-primary-lighter);
  box-shadow: var(--shadow-sm);
  transform: translateY(-1px);
}

.format-card--selected {
  border-color: var(--color-primary);
  background: var(--color-primary-bg);
}

.format-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-sm);
}

.format-card__name {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  letter-spacing: 0.02em;
}

.format-card--selected .format-card__name {
  color: var(--color-primary);
}

.format-card__check {
  font-size: 22px;
  color: var(--color-primary);
}

.format-card__desc {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  line-height: 1.5;
  margin: 0 0 var(--space-md);
}

.format-card__tag {
  display: inline-block;
  padding: 2px 8px;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-tertiary);
  background: var(--color-bg-alt);
  border-radius: var(--radius-full);
}

.format-card--selected .format-card__tag {
  color: var(--color-primary);
  background: var(--color-surface);
}

/* === 步骤操作区 === */
.step-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-md);
  padding-top: var(--space-lg);
  border-top: 1px solid var(--color-border-light);
}

.step-actions__hint {
  margin-right: auto;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.step-actions__hint strong {
  color: var(--color-primary);
  font-weight: var(--font-weight-semibold);
}

/* === 划分比例 === */
.split-area {
  display: flex;
  flex-direction: column;
  gap: var(--space-xl);
  max-width: 640px;
  margin-bottom: var(--space-xl);
}

.split-row {
  display: grid;
  grid-template-columns: 120px 1fr 80px;
  align-items: center;
  gap: var(--space-lg);
}

.split-row__head {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.split-row__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.split-row__label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-primary);
}

.split-row__pct {
  font-family: var(--font-mono);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.split-row__count {
  text-align: right;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
}

.split-summary {
  margin-top: var(--space-md);
}

.split-summary__bar {
  display: flex;
  height: 10px;
  border-radius: var(--radius-full);
  overflow: hidden;
  background: var(--color-bg-alt);
}

.split-summary__seg {
  transition: width var(--transition-base);
}

.split-summary__labels {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-md);
  margin-top: var(--space-sm);
}

.split-summary__label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

.split-summary__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

/* === 版本信息表单 === */
.version-form {
  max-width: 560px;
  margin-bottom: var(--space-xl);
}

.version-form :deep(.el-form-item__label) {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-medium);
  padding-bottom: var(--space-xs);
}

/* === 配置预览 === */
.config-preview {
  background: var(--color-bg-alt);
  border-radius: var(--radius-lg);
  padding: var(--space-lg) var(--space-xl);
  max-width: 640px;
}

.config-preview__title {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-md);
}

.config-preview__grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-md) var(--space-xl);
}

.config-preview__item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.config-preview__k {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.config-preview__v {
  font-size: var(--font-size-sm);
  color: var(--color-text-primary);
  font-weight: var(--font-weight-medium);
}

.config-tag {
  margin-right: 4px;
}

/* === 导出进度 === */
.export-progress {
  max-width: 640px;
  margin-bottom: var(--space-xl);
}

.format-status-list {
  list-style: none;
  margin: var(--space-lg) 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.format-status {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  background: var(--color-bg-alt);
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
  transition: all var(--transition-fast);
}

.format-status--done {
  background: var(--color-success-bg);
}

.format-status--running {
  background: var(--color-primary-bg);
}

.format-status__icon {
  font-size: 18px;
  color: var(--color-text-tertiary);
}

.format-status--done .format-status__icon {
  color: var(--color-success);
}

.format-status--running .format-status__icon {
  color: var(--color-primary);
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.format-status__name {
  font-weight: var(--font-weight-medium);
  color: var(--color-text-primary);
}

.format-status__state {
  margin-left: auto;
  color: var(--color-text-secondary);
  font-size: var(--font-size-xs);
}

.format-status--done .format-status__state {
  color: var(--color-success);
  font-weight: var(--font-weight-medium);
}

.format-status--running .format-status__state {
  color: var(--color-primary);
  font-weight: var(--font-weight-medium);
}

/* === 导出结果 === */
.export-result {
  max-width: 640px;
  background: var(--color-success-bg);
  border: 1px solid var(--color-success);
  border-radius: var(--radius-lg);
  padding: var(--space-lg) var(--space-xl);
  margin-bottom: var(--space-xl);
}

.result-row {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-xs) 0;
}

.result-row__k {
  flex: 0 0 80px;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.result-row__v {
  font-size: var(--font-size-sm);
  color: var(--color-text-primary);
  font-weight: var(--font-weight-medium);
  word-break: break-all;
}

.result-row__v code {
  font-family: var(--font-mono);
  background: var(--color-surface);
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
}

/* === 历史版本 === */
.versions-section {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  box-shadow: var(--shadow-xs);
}

.versions-section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-md);
}

.versions-section__title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0;
}

.version-cell {
  font-family: var(--font-mono);
  font-weight: var(--font-weight-semibold);
  color: var(--color-primary);
}

.path-cell {
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.format-tag {
  margin-right: 4px;
}

/* === 响应式 === */
@media (max-width: 768px) {
  .format-grid {
    grid-template-columns: 1fr;
  }

  .split-row {
    grid-template-columns: 1fr;
    gap: var(--space-sm);
  }

  .split-row__count {
    text-align: left;
  }

  .config-preview__grid {
    grid-template-columns: 1fr;
  }

  .job-select {
    width: 160px;
  }
}
</style>
