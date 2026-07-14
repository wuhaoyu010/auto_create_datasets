<template>
  <div class="page-container project-detail-page">
    <!-- 返回按钮 + 标题 -->
    <div class="detail-header">
      <el-button text @click="goBack" class="back-btn">
        <el-icon><ArrowLeft /></el-icon>
        返回项目列表
      </el-button>
    </div>

    <!-- 骨架屏 -->
    <template v-if="loading && !project">
      <div class="info-card skeleton-card">
        <el-skeleton :rows="4" animated />
      </div>
      <div class="stats-row">
        <div v-for="i in 4" :key="i" class="stat-card skeleton-card">
          <el-skeleton :rows="2" animated />
        </div>
      </div>
    </template>

    <template v-else-if="project">
      <!-- 项目信息卡片 -->
      <div class="info-card">
        <div class="info-card__main">
          <div class="info-card__title-row">
            <h1 class="info-card__title">{{ project.name }}</h1>
            <span
              class="status-badge"
              :class="project.status === 'active' ? 'status-badge--success' : 'status-badge--neutral'"
            >
              <span class="status-badge__dot"></span>
              {{ project.status === 'active' ? '活跃' : '已归档' }}
            </span>
          </div>
          <div class="info-card__meta">
            <span class="meta-item">
              <el-icon><Clock /></el-icon>
              创建于 {{ formatDate(project.created_at) }}
            </span>
          </div>
          <div class="info-card__classes">
            <span
              v-for="cls in (project.class_schema || [])"
              :key="cls.class_name"
              class="class-chip"
              :style="{ '--chip-color': cls.color }"
            >
              <span class="class-chip__name">{{ cls.class_name }}</span>
              <span class="class-chip__type">{{ cls.annotation_type }}</span>
            </span>
            <span v-if="!(project.class_schema || []).length" class="no-classes">暂无类别配置</span>
          </div>
        </div>
        <div class="info-card__actions">
          <el-upload
            :show-file-list="false"
            :before-upload="handleCVATUpload"
            accept=".zip"
          >
            <el-button type="primary" :loading="uploadingCVAT">
              <el-icon><Upload /></el-icon>
              导入CVAT
            </el-button>
          </el-upload>
          <el-button :loading="importingLocal" @click="openLocalImportDialog">
            <el-icon><FolderOpened /></el-icon>
            导入本地目录
          </el-button>
          <el-upload
            :show-file-list="false"
            :before-upload="handleBackgroundUpload"
            accept="image/*"
          >
            <el-button :loading="uploadingBg">
              <el-icon><Picture /></el-icon>
              上传背景图
            </el-button>
          </el-upload>
          <el-button
            v-if="project.status === 'active'"
            @click="handleArchive"
          >
            <el-icon><FolderOpened /></el-icon>
            归档
          </el-button>
        </div>
      </div>

      <!-- 统计卡片 -->
      <div class="stats-row">
        <div class="stat-card">
          <div class="stat-card__icon stat-card__icon--defect">
            <el-icon><Box /></el-icon>
          </div>
          <div class="stat-card__body">
            <div class="stat-card__value">{{ stats.defect_count ?? 0 }}</div>
            <div class="stat-card__label">缺陷样本</div>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-card__icon stat-card__icon--bg">
            <el-icon><Picture /></el-icon>
          </div>
          <div class="stat-card__body">
            <div class="stat-card__value">{{ stats.background_count ?? 0 }}</div>
            <div class="stat-card__label">背景图</div>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-card__icon stat-card__icon--job">
            <el-icon><List /></el-icon>
          </div>
          <div class="stat-card__body">
            <div class="stat-card__value">{{ stats.job_count ?? 0 }}</div>
            <div class="stat-card__label">作业数</div>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-card__icon stat-card__icon--version">
            <el-icon><Files /></el-icon>
          </div>
          <div class="stat-card__body">
            <div class="stat-card__value">{{ stats.version_count ?? 0 }}</div>
            <div class="stat-card__label">版本数</div>
          </div>
        </div>
      </div>

      <!-- CVAT 导入结果提示 -->
      <el-alert
        v-if="importResult"
        :title="`CVAT 导入完成：共 ${importResult.total ?? 0} 条，缺陷 ${importResult.defect_count ?? 0} 个，背景 ${importResult.background_count ?? 0} 张`"
        type="success"
        show-icon
        :closable="true"
        @close="importResult = null"
        class="import-alert"
      />

      <!-- Tab 标签页 -->
      <div class="tab-card">
        <el-tabs v-model="activeTab" @tab-change="handleTabChange">
          <!-- 缺陷库 -->
          <el-tab-pane label="缺陷库" name="defects">
            <div class="tab-toolbar">
              <el-select
                v-model="defectClassFilter"
                placeholder="按类别筛选"
                clearable
                class="class-filter"
                @change="onDefectFilterChange"
              >
                <el-option
                  v-for="cls in (project.class_schema || [])"
                  :key="cls.class_name"
                  :label="cls.class_name"
                  :value="cls.class_name"
                />
              </el-select>
              <el-button :icon="Refresh" @click="loadDefects">刷新</el-button>
            </div>
            <el-table :data="defects" v-loading="loadingDefects" stripe>
              <el-table-column label="预览" width="90" align="center">
                <template #default="{ row, $index }">
                  <LazyImage
                    v-if="row.extracted_png_path || row.source_image_path"
                    :path="row.extracted_png_path || row.source_image_path"
                    :size="120"
                    :width="60"
                    :height="60"
                    fit="contain"
                    :radius="4"
                    class="cursor-pointer"
                    @click="openDefectPreview($index)"
                  />
                  <span v-else class="text-muted">-</span>
                </template>
              </el-table-column>
              <el-table-column prop="class_name" label="类别" width="140" />
              <el-table-column prop="annotation_type" label="标注类型" width="120" />
              <el-table-column label="尺寸" width="140">
                <template #default="{ row }">
                  <span v-if="row.width && row.height">{{ row.width }} × {{ row.height }}</span>
                  <span v-else class="text-muted">-</span>
                </template>
              </el-table-column>
              <el-table-column label="来源" width="140">
                <template #default="{ row }">
                  <el-tag size="small" type="info">{{ row.source || 'cvat' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="创建时间" min-width="180">
                <template #default="{ row }">
                  {{ formatDate(row.created_at) }}
                </template>
              </el-table-column>
              <template #empty>
                <div class="table-empty">暂无缺陷样本，导入CVAT数据或上传素材</div>
              </template>
            </el-table>
            <el-pagination
              v-if="defectTotal > defectPageSize"
              v-model:current-page="defectPage"
              :page-size="defectPageSize"
              :total="defectTotal"
              layout="prev, pager, next, total"
              background
              @current-change="onDefectPageChange"
            />
          </el-tab-pane>

          <!-- 背景库 -->
          <el-tab-pane label="背景库" name="backgrounds">
            <div class="tab-toolbar">
              <el-button :icon="Refresh" @click="loadBackgrounds">刷新</el-button>
            </div>
            <el-table :data="backgrounds" v-loading="loadingBackgrounds" stripe>
              <el-table-column label="预览" width="90" align="center">
                <template #default="{ row, $index }">
                  <LazyImage
                    v-if="row.image_path"
                    :path="row.image_path"
                    :size="120"
                    :width="60"
                    :height="60"
                    fit="cover"
                    :radius="4"
                    class="cursor-pointer"
                    @click="openBackgroundPreview($index)"
                  />
                  <span v-else class="text-muted">-</span>
                </template>
              </el-table-column>
              <el-table-column label="文件路径" min-width="240" show-overflow-tooltip>
                <template #default="{ row }">
                  <span class="mono-text">{{ row.image_path || '-' }}</span>
                </template>
              </el-table-column>
              <el-table-column label="尺寸" width="140">
                <template #default="{ row }">
                  <span v-if="row.width && row.height">{{ row.width }} × {{ row.height }}</span>
                  <span v-else class="text-muted">-</span>
                </template>
              </el-table-column>
              <el-table-column label="来源" width="140">
                <template #default="{ row }">
                  <el-tag size="small" type="info">{{ row.source || 'manual' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="创建时间" min-width="180">
                <template #default="{ row }">
                  {{ formatDate(row.created_at) }}
                </template>
              </el-table-column>
              <template #empty>
                <div class="table-empty">暂无背景图，点击上方"上传背景图"添加</div>
              </template>
            </el-table>
            <el-pagination
              v-if="bgTotal > bgPageSize"
              v-model:current-page="bgPage"
              :page-size="bgPageSize"
              :total="bgTotal"
              layout="prev, pager, next, total"
              background
              @current-change="onBgPageChange"
            />
          </el-tab-pane>

          <!-- 作业管理 -->
          <el-tab-pane label="作业管理" name="jobs">
            <div class="tab-toolbar">
              <el-button type="primary" @click="openJobDialog">
                <el-icon><Plus /></el-icon>
                创建作业
              </el-button>
              <el-button :icon="Refresh" @click="loadJobs">刷新</el-button>
            </div>
            <el-table :data="jobs" v-loading="loadingJobs" stripe>
              <el-table-column label="作业ID" width="180" show-overflow-tooltip>
                <template #default="{ row }">
                  <span class="mono-text">{{ row.job_id || row.id }}</span>
                </template>
              </el-table-column>
              <el-table-column label="状态" width="110" align="center">
                <template #default="{ row }">
                  <el-tag :type="getJobStatusTagType(row.status)" size="small">
                    {{ getJobStatusText(row.status) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="进度" min-width="220">
                <template #default="{ row }">
                  <el-progress
                    :percentage="computeJobProgress(row)"
                    :status="getProgressStatus(row.status)"
                  />
                </template>
              </el-table-column>
              <el-table-column label="目标数量" width="100" align="center">
                <template #default="{ row }">
                  {{ row.config?.target_count ?? row.total_tasks ?? '-' }}
                </template>
              </el-table-column>
              <el-table-column label="创建时间" width="180">
                <template #default="{ row }">
                  {{ formatDate(row.created_at) }}
                </template>
              </el-table-column>
              <el-table-column label="操作" width="200" align="center" fixed="right">
                <template #default="{ row }">
                  <el-button size="small" @click="goJobDetail(row.job_id || row.id)">详情</el-button>
                  <el-button
                    v-if="row.status === 'running'"
                    size="small"
                    type="warning"
                    @click="handlePauseJob(row)"
                  >暂停</el-button>
                  <el-button
                    v-else-if="row.status === 'paused'"
                    size="small"
                    type="success"
                    @click="handleResumeJob(row)"
                  >恢复</el-button>
                  <el-button
                    v-else-if="row.status === 'pending'"
                    size="small"
                    type="primary"
                    @click="handleRunJob(row)"
                  >启动</el-button>
                </template>
              </el-table-column>
              <template #empty>
                <div class="table-empty">暂无作业，点击"创建作业"开始合成</div>
              </template>
            </el-table>
          </el-tab-pane>

          <!-- 版本历史 -->
          <el-tab-pane label="版本历史" name="versions">
            <div class="tab-toolbar">
              <el-button :icon="Refresh" @click="loadVersions">刷新</el-button>
            </div>
            <el-table :data="versions" v-loading="loadingVersions" stripe>
              <el-table-column label="版本标签" width="180">
                <template #default="{ row }">
                  <el-tag size="small">{{ row.version_tag }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="图片总数" width="120" align="center">
                <template #default="{ row }">
                  {{ row.total_images ?? 0 }}
                </template>
              </el-table-column>
              <el-table-column label="导出格式" min-width="200">
                <template #default="{ row }">
                  <el-tag
                    v-for="fmt in (row.export_formats || [])"
                    :key="fmt"
                    size="small"
                    type="info"
                    class="format-tag"
                  >{{ fmt }}</el-tag>
                  <span v-if="!(row.export_formats || []).length" class="text-muted">-</span>
                </template>
              </el-table-column>
              <el-table-column label="创建时间" width="180">
                <template #default="{ row }">
                  {{ formatDate(row.created_at) }}
                </template>
              </el-table-column>
              <el-table-column label="操作" width="120" align="center">
                <template #default="{ row }">
                  <el-button
                    v-if="row.file_path"
                    size="small"
                    type="primary"
                    @click="downloadVersion(row.file_path)"
                  >下载</el-button>
                  <span v-else class="text-muted">-</span>
                </template>
              </el-table-column>
              <template #empty>
                <div class="table-empty">暂无版本，完成作业后可导出数据集版本</div>
              </template>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>
    </template>

    <!-- 空状态：项目不存在 -->
    <div v-else class="empty-state empty-state--card">
      <el-icon class="empty-state__icon"><WarningFilled /></el-icon>
      <div class="empty-state__title">项目不存在或加载失败</div>
      <el-button type="primary" @click="goBack">返回项目列表</el-button>
    </div>

    <!-- 创建作业对话框 -->
    <el-dialog
      v-model="jobDialogVisible"
      title="创建批量作业"
      width="640px"
      @closed="resetJobForm"
    >
      <el-form :model="jobForm" label-width="140px" label-position="top">
        <el-form-item label="目标数量">
          <el-input-number v-model="jobForm.target_count" :min="1" :max="100000" />
        </el-form-item>
        <el-form-item label="多缺陷合成">
          <el-switch v-model="jobForm.multi_defect" />
        </el-form-item>
        <el-form-item v-if="jobForm.multi_defect" label="每图最大缺陷数">
          <el-input-number v-model="jobForm.max_defects_per_image" :min="1" :max="10" />
        </el-form-item>
        <el-form-item label="增强预设">
          <el-select v-model="jobForm.aug_preset" class="full-width">
            <el-option
              v-for="p in augPresets"
              :key="p.value"
              :label="p.label"
              :value="p.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="启用审核">
          <el-switch v-model="jobForm.enable_review" />
        </el-form-item>
        <el-form-item label="导出格式">
          <el-checkbox-group v-model="jobForm.export_formats">
            <el-checkbox label="yolo">YOLO</el-checkbox>
            <el-checkbox label="coco">COCO</el-checkbox>
            <el-checkbox label="cvat">CVAT</el-checkbox>
            <el-checkbox label="voc">VOC</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="jobDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creatingJob" @click="submitCreateJob">
          确认创建
        </el-button>
      </template>
    </el-dialog>

    <!-- 导入本地目录对话框 -->
    <el-dialog v-model="localImportVisible" title="导入本地 CVAT 目录" width="560px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        class="import-tip-alert"
      >
        <template #title>
          目录须包含 annotations.xml 和 images/ 子目录。每次导入会追加到素材库，支持合并多个数据集。
        </template>
      </el-alert>
      <el-form label-position="top" style="margin-top: 16px">
        <el-form-item label="数据集目录路径">
          <el-input
            v-model="localImportDir"
            placeholder="/home/ubuntu/projects/auto_create_datasets/dataset_3882"
            clearable
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="localImportVisible = false">取消</el-button>
        <el-button type="primary" :loading="importingLocal" @click="submitLocalImport">
          确认导入
        </el-button>
      </template>
    </el-dialog>

    <!-- 图片预览对话框 -->
    <ImagePreviewer
      v-model:visible="previewVisible"
      :paths="previewPaths"
      v-model:current-index="previewIndex"
      :total-count="previewTotalCount"
      :load-more="previewLoadMore"
      :title="previewTitle"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft,
  Clock,
  Upload,
  Picture,
  Box,
  List,
  Files,
  Plus,
  Refresh,
  FolderOpened,
  WarningFilled,
} from '@element-plus/icons-vue'
import { synthesisAPI } from '@/services/api'
import { useApi } from '@/composables/useApi'
import LazyImage from '@/components/LazyImage.vue'
import ImagePreviewer from '@/components/ImagePreviewer.vue'
import type {
  Project,
  DefectSample,
  BackgroundImage,
  BatchJob,
  DatasetVersion,
  ProjectStats,
} from '@/types/synthesis'

const route = useRoute()
const router = useRouter()
const { call, confirm } = useApi()
const projectId = route.params.id as string

const loading = ref(false)
const project = ref<Project | null>(null)
const stats = ref<ProjectStats>({
  defect_count: 0,
  background_count: 0,
  job_count: 0,
  version_count: 0,
})

const activeTab = ref('defects')
const importResult = ref<{ total?: number; defect_count?: number; background_count?: number } | null>(null)

// 缺陷库（服务端分页）
const defects = ref<DefectSample[]>([])
const loadingDefects = ref(false)
const defectClassFilter = ref('')
const defectPage = ref(1)
const defectPageSize = 20
const defectTotal = ref(0)

// 背景库（服务端分页）
const backgrounds = ref<BackgroundImage[]>([])
const loadingBackgrounds = ref(false)
const bgPage = ref(1)
const bgPageSize = 20
const bgTotal = ref(0)

// 作业
const jobs = ref<BatchJob[]>([])
const loadingJobs = ref(false)
const jobsLoaded = ref(false)

// 版本
const versions = ref<DatasetVersion[]>([])
const loadingVersions = ref(false)
const versionsLoaded = ref(false)

// 上传
const uploadingCVAT = ref(false)
const uploadingBg = ref(false)

// 本地目录导入
const importingLocal = ref(false)
const localImportVisible = ref(false)
const localImportDir = ref('')

// 图片预览
const previewVisible = ref(false)
const previewPaths = ref<string[]>([])
const previewIndex = ref(0)
const previewTitle = ref('图片预览')
const previewTotalCount = ref(0)
const previewType = ref<'defect' | 'background'>('defect')
const previewNextPage = ref(1)

// 创建作业
const jobDialogVisible = ref(false)
const creatingJob = ref(false)

const augPresets = [
  { label: '随机 (random)', value: 'random' },
  { label: '春季 (spring)', value: 'spring' },
  { label: '夏季 (summer)', value: 'summer' },
  { label: '秋季 (autumn)', value: 'autumn' },
  { label: '冬季 (winter)', value: 'winter' },
  { label: '日光 (daylight)', value: 'daylight' },
  { label: '黄金时刻 (golden_hour)', value: 'golden_hour' },
  { label: '低光 (low_light)', value: 'low_light' },
  { label: '逆光 (backlight)', value: 'backlight' },
  { label: '雨天 (rain)', value: 'rain' },
  { label: '雾天 (fog)', value: 'fog' },
  { label: '夜间 (night)', value: 'night' },
]

const jobForm = reactive({
  target_count: 100,
  multi_defect: false,
  max_defects_per_image: 3,
  aug_preset: 'random',
  enable_review: false,
  export_formats: ['yolo'] as string[],
})

// 加载项目
const loadProject = async () => {
  loading.value = true
  const result = await call(
    () => synthesisAPI.projects.get(projectId),
    { showError: true, errorMsg: '加载项目失败' }
  )
  if (result) {
    project.value = result as Project
    await loadStats()
  } else {
    project.value = null
  }
  loading.value = false
}

const loadStats = async () => {
  const result = await call<ProjectStats>(
    () => synthesisAPI.assets.getStats(projectId),
    { showError: false }
  )
  if (result) {
    stats.value = result
  }
}

const refreshAll = async () => {
  await Promise.all([loadStats(), loadDefects(true), loadBackgrounds(true)])
}

// 缺陷库（服务端分页）
const loadDefects = async (_force = false) => {
  loadingDefects.value = true
  const result = await call(
    () => synthesisAPI.assets.listDefectsPaginated(projectId, {
      page: defectPage.value,
      page_size: defectPageSize,
      class_name: defectClassFilter.value || undefined,
    }),
    { showError: true, errorMsg: '加载缺陷库失败' }
  )
  loadingDefects.value = false
  if (result) {
    const data = result as any
    defects.value = data?.items ?? []
    defectTotal.value = data?.total ?? 0
  }
}

const onDefectFilterChange = () => {
  defectPage.value = 1
  loadDefects(true)
}

const onDefectPageChange = (page: number) => {
  defectPage.value = page
  loadDefects(true)
}

// 背景库（服务端分页）
const loadBackgrounds = async (_force = false) => {
  loadingBackgrounds.value = true
  const result = await call(
    () => synthesisAPI.assets.listBackgroundsPaginated(projectId, {
      page: bgPage.value,
      page_size: bgPageSize,
    }),
    { showError: true, errorMsg: '加载背景库失败' }
  )
  loadingBackgrounds.value = false
  if (result) {
    const data = result as any
    backgrounds.value = data?.items ?? []
    bgTotal.value = data?.total ?? 0
  }
}

const onBgPageChange = (page: number) => {
  bgPage.value = page
  loadBackgrounds(true)
}

// 作业
const loadJobs = async (force = false) => {
  if (!force && jobsLoaded.value) return
  loadingJobs.value = true
  const result = await call(
    () => synthesisAPI.jobs.list(projectId),
    { showError: true, errorMsg: '加载作业列表失败' }
  )
  loadingJobs.value = false
  if (result) {
    const data = result as any
    jobs.value = Array.isArray(data) ? data : (data?.items ?? [])
    jobsLoaded.value = true
  }
}

// 版本
const loadVersions = async (force = false) => {
  if (!force && versionsLoaded.value) return
  loadingVersions.value = true
  const result = await call(
    () => synthesisAPI.export.listVersions(projectId),
    { showError: true, errorMsg: '加载版本历史失败' }
  )
  loadingVersions.value = false
  if (result) {
    const data = result as any
    versions.value = Array.isArray(data) ? data : (data?.items ?? [])
    versionsLoaded.value = true
  }
}

const handleTabChange = (name: string | number) => {
  const tab = String(name)
  if (tab === 'defects') loadDefects()
  else if (tab === 'backgrounds') loadBackgrounds()
  else if (tab === 'jobs') loadJobs()
  else if (tab === 'versions') loadVersions()
}

// 上传 CVAT
const handleCVATUpload = async (file: File) => {
  uploadingCVAT.value = true
  const result = await call(
    () => synthesisAPI.importCVAT(projectId, file),
    { successMsg: 'CVAT数据导入成功', errorMsg: 'CVAT导入失败' }
  )
  uploadingCVAT.value = false
  if (result) {
    const r = result as any
    importResult.value = {
      total: r?.total ?? r?.total_count,
      defect_count: r?.defect_count ?? r?.defects,
      background_count: r?.background_count ?? r?.backgrounds,
    }
    await refreshAll()
  }
  return false
}

// 本地目录导入
const openLocalImportDialog = () => {
  localImportDir.value = ''
  localImportVisible.value = true
}

const submitLocalImport = async () => {
  if (!localImportDir.value.trim()) {
    ElMessage.warning('请输入数据集目录路径')
    return
  }
  importingLocal.value = true
  const result = await call(
    () => synthesisAPI.importLocalDataset(projectId, localImportDir.value.trim()),
    { successMsg: '本地目录导入成功', errorMsg: '本地目录导入失败' }
  )
  importingLocal.value = false
  if (result) {
    const r = result as any
    importResult.value = {
      total: r?.total ?? r?.total_images,
      defect_count: r?.defect_count ?? r?.defects_imported,
      background_count: r?.background_count ?? r?.backgrounds_imported,
    }
    localImportVisible.value = false
    await refreshAll()
  }
}

// 图片预览
const openPreview = (
  paths: string[],
  index: number,
  title: string = '图片预览',
  type: 'defect' | 'background',
  totalCount: number,
  currentPage: number
) => {
  if (paths.length === 0) return
  previewPaths.value = paths
  previewIndex.value = index
  previewTitle.value = title
  previewType.value = type
  previewTotalCount.value = totalCount
  previewNextPage.value = currentPage + 1
  previewVisible.value = true
}

// 加载更多图片（无限翻页）
const previewLoadMore = async (): Promise<string[]> => {
  const type = previewType.value
  const nextPage = previewNextPage.value

  try {
    if (type === 'defect') {
      const data = await call(() =>
        synthesisAPI.assets.listDefectsPaginated(projectId, {
          page: nextPage,
          page_size: defectPageSize,
          class_name: defectClassFilter.value || undefined,
        })
      ) as any
      if (!data) return []
      previewNextPage.value = nextPage + 1
      return (data.items || [])
        .map((d: any) => d.extracted_png_path || d.source_image_path)
        .filter(Boolean) as string[]
    } else {
      const data = await call(() =>
        synthesisAPI.assets.listBackgroundsPaginated(projectId, {
          page: nextPage,
          page_size: bgPageSize,
        })
      ) as any
      if (!data) return []
      previewNextPage.value = nextPage + 1
      return (data.items || [])
        .map((b: any) => b.image_path)
        .filter(Boolean) as string[]
    }
  } catch {
    return []
  }
}

// 缺陷库预览
const openDefectPreview = (index: number) => {
  const paths = defects.value
    .map((d) => d.extracted_png_path || d.source_image_path)
    .filter(Boolean) as string[]
  openPreview(paths, index, '缺陷样本预览', 'defect', defectTotal.value, defectPage.value)
}

// 背景库预览
const openBackgroundPreview = (index: number) => {
  const paths = backgrounds.value.map((b) => b.image_path).filter(Boolean) as string[]
  openPreview(paths, index, '背景图预览', 'background', bgTotal.value, bgPage.value)
}

// 上传背景图
const handleBackgroundUpload = async (file: File) => {
  uploadingBg.value = true
  const result = await call(
    () => synthesisAPI.assets.uploadBackground(projectId, file),
    { successMsg: '背景图上传成功', errorMsg: '背景图上传失败' }
  )
  uploadingBg.value = false
  if (result) {
    await Promise.all([loadStats(), loadBackgrounds(true)])
  }
  return false
}

// 归档
const handleArchive = async () => {
  if (!project.value) return
  const ok = await confirm(
    `确认将项目「${project.value.name}」归档？`,
    '归档项目'
  )
  if (!ok) return
  const result = await call(
    () => synthesisAPI.projects.updateStatus(projectId, 'archived'),
    { successMsg: '归档成功' }
  )
  if (result) {
    project.value = { ...project.value, status: 'archived' }
  }
}

// 创建作业
const openJobDialog = () => {
  jobDialogVisible.value = true
}

const resetJobForm = () => {
  jobForm.target_count = 100
  jobForm.multi_defect = false
  jobForm.max_defects_per_image = 3
  jobForm.aug_preset = 'random'
  jobForm.enable_review = false
  jobForm.export_formats = ['yolo']
}

const submitCreateJob = async () => {
  if (jobForm.target_count <= 0) {
    ElMessage.warning('目标数量必须大于0')
    return
  }
  if (jobForm.export_formats.length === 0) {
    ElMessage.warning('请至少选择一种导出格式')
    return
  }
  creatingJob.value = true
  const result = await call(
    () => synthesisAPI.jobs.create({
      project_id: projectId,
      config: {
        target_count: jobForm.target_count,
        multi_defect: jobForm.multi_defect,
        max_defects_per_image: jobForm.max_defects_per_image,
        aug_preset: jobForm.aug_preset,
        enable_review: jobForm.enable_review,
        enable_auto_filter: true,
        export_formats: jobForm.export_formats,
      },
    }),
    { successMsg: '作业创建成功', errorMsg: '创建作业失败' }
  )
  creatingJob.value = false
  if (result) {
    jobDialogVisible.value = false
    await Promise.all([loadJobs(true), loadStats()])
  }
}

// 作业操作
const handlePauseJob = async (job: BatchJob) => {
  const jobId = job.job_id || (job as any).id
  const ok = await confirm('确认暂停该作业？', '暂停作业')
  if (!ok) return
  await call(() => synthesisAPI.jobs.pause(jobId), { successMsg: '作业已暂停' })
  await loadJobs(true)
}

const handleResumeJob = async (job: BatchJob) => {
  const jobId = job.job_id || (job as any).id
  const ok = await confirm('确认恢复该作业？', '恢复作业')
  if (!ok) return
  await call(() => synthesisAPI.jobs.resume(jobId), { successMsg: '作业已恢复' })
  await loadJobs(true)
}

const handleRunJob = async (job: BatchJob) => {
  const jobId = job.job_id || (job as any).id
  const ok = await confirm('确认启动该作业？', '启动作业')
  if (!ok) return
  await call(() => synthesisAPI.jobs.run(jobId), { successMsg: '作业已启动' })
  await loadJobs(true)
}

const computeJobProgress = (job: BatchJob): number => {
  const total = job.total_tasks || 0
  if (!total) return 0
  const done = (job.completed || 0) + (job.failed || 0)
  return Math.min(100, Math.round((done / total) * 100))
}

const getProgressStatus = (status: string): 'success' | 'exception' | 'warning' | undefined => {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'exception'
  if (status === 'paused') return 'warning'
  return undefined
}

const downloadVersion = (filePath: string) => {
  if (!filePath) return
  window.open(filePath, '_blank')
}

const goBack = () => {
  router.push('/synthesis/projects')
}

const goJobDetail = (jobId: string) => {
  router.push(`/synthesis/jobs/${jobId}`)
}

const getJobStatusTagType = (status: string): 'success' | 'info' | 'warning' | 'danger' => {
  if (status === 'completed') return 'success'
  if (status === 'running') return 'warning'
  if (status === 'failed') return 'danger'
  return 'info'
}

const getJobStatusText = (status: string): string => {
  const map: Record<string, string> = {
    pending: '待处理',
    running: '运行中',
    completed: '已完成',
    failed: '失败',
    paused: '已暂停',
  }
  return map[status] || status || '-'
}

const formatDate = (dateString: string | null) => {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleString('zh-CN')
}

onMounted(async () => {
  await loadProject()
  if (project.value) {
    await loadDefects()
  }
})
</script>

<style scoped>
.project-detail-page {
  padding: var(--space-xl);
  max-width: var(--content-max-width);
  margin: 0 auto;
}

.detail-header {
  margin-bottom: var(--space-lg);
}

.back-btn {
  padding-left: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.info-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  margin-bottom: var(--space-lg);
  box-shadow: var(--shadow-xs);
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-xl);
  flex-wrap: wrap;
}

.info-card__main {
  flex: 1;
  min-width: 0;
}

.info-card__title-row {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  margin-bottom: var(--space-sm);
  flex-wrap: wrap;
}

.info-card__title {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  line-height: 1.2;
  margin: 0;
}

.info-card__meta {
  margin-bottom: var(--space-md);
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
}

.info-card__classes {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
}

.class-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  padding: 4px 12px 4px 22px;
  border-radius: var(--radius-full);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-medium);
  background-color: var(--color-bg-alt);
  color: var(--color-text-secondary);
  position: relative;
  line-height: 1.5;
}

.class-chip::before {
  content: '';
  position: absolute;
  left: 8px;
  top: 50%;
  transform: translateY(-50%);
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background-color: var(--chip-color, var(--color-primary));
}

.class-chip__type {
  color: var(--color-text-tertiary);
  font-size: 11px;
  font-family: var(--font-mono);
}

.no-classes {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  font-style: italic;
}

.info-card__actions {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-lg);
  margin-bottom: var(--space-lg);
}

.stat-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  display: flex;
  align-items: center;
  gap: var(--space-md);
  box-shadow: var(--shadow-xs);
  transition: box-shadow var(--transition-base);
}

.stat-card:hover {
  box-shadow: var(--shadow-sm);
}

.stat-card__icon {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 22px;
  flex-shrink: 0;
}

.stat-card__icon--defect {
  color: var(--color-warning);
  background-color: var(--color-warning-bg);
}

.stat-card__icon--bg {
  color: var(--color-info);
  background-color: var(--color-info-bg);
}

.stat-card__icon--job {
  color: var(--color-primary);
  background-color: var(--color-primary-bg);
}

.stat-card__icon--version {
  color: var(--color-success);
  background-color: var(--color-success-bg);
}

.stat-card__body {
  min-width: 0;
}

.stat-card__value {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  line-height: 1.2;
}

.stat-card__label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  margin-top: 2px;
}

.import-alert {
  margin-bottom: var(--space-lg);
}

.tab-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  box-shadow: var(--shadow-xs);
}

.tab-toolbar {
  display: flex;
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
  align-items: center;
}

.class-filter {
  width: 200px;
}

.full-width {
  width: 100%;
}

.format-tag {
  margin-right: var(--space-xs);
  margin-bottom: var(--space-xs);
}

.text-muted {
  color: var(--color-text-tertiary);
}

.mono-text {
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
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

.import-tip-alert {
  margin-bottom: var(--space-md);
}

.table-empty {
  padding: var(--space-xl);
  color: var(--color-text-tertiary);
  font-size: var(--font-size-sm);
}

.skeleton-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
}

.empty-state--card {
  background-color: var(--color-surface);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-3xl) var(--space-xl);
  margin-top: var(--space-xl);
}

@media (max-width: 1024px) {
  .stats-row {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 768px) {
  .stats-row {
    grid-template-columns: 1fr;
  }

  .info-card {
    flex-direction: column;
  }

  .info-card__actions {
    width: 100%;
  }
}
</style>
