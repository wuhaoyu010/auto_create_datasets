<template>
  <div class="page-container task-create-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <h1 class="page-title">单张合成 · 快速验证</h1>
        <p class="page-subtitle">选择模板、背景与对象，生成单张合成图用于快速验证效果</p>
      </div>
      <div class="page-header__right">
        <el-button :icon="Upload" @click="showUploadBackgroundDialog = true">
          上传新背景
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
        <span>此为<strong>单张快速验证</strong>入口，用于测试合成效果。大批量生产请前往</span>
        <router-link to="/synthesis/projects" class="banner-link">项目管理</router-link>
        <span>创建项目并批量生成。</span>
      </template>
    </el-alert>

    <el-form
      ref="formRef"
      :model="formData"
      :rules="formRules"
      label-position="top"
      v-loading="loading"
    >
      <!-- 模板选择 -->
      <el-card class="form-card" shadow="never">
        <div class="section-header">
          <h2 class="section-title">
            <el-icon><Document /></el-icon>
            模板选择
          </h2>
        </div>
        <el-form-item label="选择模板" prop="template_id">
          <el-select
            v-model="formData.template_id"
            placeholder="请选择模板"
            filterable
            class="full-width"
            @change="handleTemplateChange"
          >
            <el-option
              v-for="template in templates"
              :key="template.id"
              :label="template.name"
              :value="template.id"
            >
              <span class="template-option__name">{{ template.name }}</span>
              <span class="template-option__desc">{{ template.description }}</span>
            </el-option>
          </el-select>
        </el-form-item>
      </el-card>

      <!-- 背景选择 -->
      <el-card class="form-card" shadow="never">
        <div class="section-header">
          <h2 class="section-title">
            <el-icon><Picture /></el-icon>
            背景选择
          </h2>
          <span class="section-hint">已选 {{ formData.background_asset_id ? 1 : 0 }} / {{ backgrounds.length }}</span>
        </div>
        <el-form-item prop="background_asset_id">
          <div v-if="backgrounds.length === 0" class="empty-state empty-state--inline">
            <el-icon class="empty-state__icon"><Picture /></el-icon>
            <div class="empty-state__title">暂无背景素材</div>
            <div class="empty-state__description">点击右上角"上传新背景"添加</div>
          </div>
          <div v-else class="asset-grid">
            <div
              v-for="bg in backgrounds"
              :key="bg.id"
              class="selectable-card"
              :class="{ 'selectable-card--active': formData.background_asset_id === bg.id }"
              @click="formData.background_asset_id = bg.id"
            >
              <div class="selectable-card__preview">
                <el-image
                  :src="bg.thumbnail_url || bg.file_url"
                  fit="cover"
                  class="preview-image"
                >
                  <template #error>
                    <div class="image-placeholder">
                      <el-icon><Picture /></el-icon>
                    </div>
                  </template>
                </el-image>
              </div>
              <div class="selectable-card__name" :title="bg.filename">{{ bg.filename }}</div>
              <el-icon v-if="formData.background_asset_id === bg.id" class="selectable-card__check">
                <CircleCheckFilled />
              </el-icon>
            </div>
          </div>
        </el-form-item>
      </el-card>

      <!-- 对象选择 -->
      <el-card class="form-card" shadow="never">
        <div class="section-header">
          <h2 class="section-title">
            <el-icon><Box /></el-icon>
            对象选择
          </h2>
          <div class="section-header__actions">
            <span class="section-hint">已选 {{ formData.object_asset_ids.length }}</span>
            <el-select
              v-model="selectedCategory"
              placeholder="按类别筛选"
              clearable
              class="category-filter"
            >
              <el-option label="全部" value="" />
              <el-option label="吸烟" value="smoking" />
              <el-option label="烟雾" value="smoke" />
              <el-option label="手机" value="phone" />
              <el-option label="火焰" value="fire" />
              <el-option label="其他" value="other" />
            </el-select>
          </div>
        </div>
        <el-form-item prop="object_asset_ids">
          <div v-if="objectsByCategory.length === 0" class="empty-state empty-state--inline">
            <el-icon class="empty-state__icon"><Box /></el-icon>
            <div class="empty-state__title">暂无对象素材</div>
            <div class="empty-state__description">请先在素材库中添加对象素材</div>
          </div>
          <div v-else class="asset-grid">
            <div
              v-for="obj in objectsByCategory"
              :key="obj.id"
              class="selectable-card"
              :class="{ 'selectable-card--active': formData.object_asset_ids.includes(obj.id) }"
              @click="toggleObject(obj.id)"
            >
              <div class="selectable-card__preview">
                <el-image
                  :src="obj.thumbnail_url || obj.file_url"
                  fit="contain"
                  class="preview-image"
                >
                  <template #error>
                    <div class="image-placeholder">
                      <el-icon><Picture /></el-icon>
                    </div>
                  </template>
                </el-image>
              </div>
              <div class="selectable-card__body">
                <span class="status-badge" :class="getCategoryBadgeClass(obj.category)">
                  <span class="status-badge__dot"></span>
                  {{ getCategoryText(obj.category) }}
                </span>
                <div class="selectable-card__name" :title="obj.filename">{{ obj.filename }}</div>
              </div>
              <el-icon v-if="formData.object_asset_ids.includes(obj.id)" class="selectable-card__check">
                <CircleCheckFilled />
              </el-icon>
            </div>
          </div>
        </el-form-item>
      </el-card>

      <!-- 配置参数 -->
      <el-card class="form-card" shadow="never">
        <div class="section-header">
          <h2 class="section-title">
            <el-icon><Setting /></el-icon>
            配置参数
          </h2>
        </div>
        <div v-if="currentTemplate" class="config-section">
          <div class="config-grid">
            <el-form-item
              v-for="key in configKeys"
              :key="key"
              :label="configSchema[key]?.title || key"
              :prop="'config.' + key"
            >
              <el-input-number
                v-if="configSchema[key]?.type === 'number'"
                v-model="formData.config[key]"
                :min="configSchema[key]?.minimum"
                :max="configSchema[key]?.maximum"
                :step="configSchema[key]?.multipleOf || 1"
                controls-position="right"
                class="full-width"
              />
              <el-select
                v-else-if="configSchema[key]?.enum"
                v-model="formData.config[key]"
                class="full-width"
              >
                <el-option
                  v-for="option in configSchema[key]?.enum"
                  :key="option"
                  :label="option"
                  :value="option"
                />
              </el-select>
              <el-input
                v-else
                v-model="formData.config[key]"
                class="full-width"
              />
            </el-form-item>
          </div>
        </div>
        <div v-else class="empty-state empty-state--inline">
          <el-icon class="empty-state__icon"><Setting /></el-icon>
          <div class="empty-state__title">请先选择模板</div>
          <div class="empty-state__description">选择模板后将显示对应的配置参数</div>
        </div>
      </el-card>

      <!-- 提交按钮区 -->
      <div class="submit-bar">
        <el-button size="large" @click="handleReset">
          <el-icon><RefreshLeft /></el-icon>
          重置
        </el-button>
        <el-button
          type="primary"
          size="large"
          :loading="submitting"
          @click="handleSubmit"
        >
          <el-icon><Check /></el-icon>
          创建任务
        </el-button>
      </div>
    </el-form>

    <!-- 上传背景对话框 -->
    <el-dialog
      v-model="showUploadBackgroundDialog"
      title="上传背景图片"
      width="520px"
      @closed="resetBackgroundUpload"
    >
      <el-upload
        ref="bgUploadRef"
        drag
        action="#"
        :auto-upload="false"
        :on-change="handleBackgroundFileChange"
        :on-remove="handleBackgroundFileRemove"
        accept="image/png"
        :limit="1"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">
          拖拽PNG文件到此处或<em>点击上传</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">仅支持PNG格式，建议尺寸1920x1080</div>
        </template>
      </el-upload>
      <template #footer>
        <el-button @click="showUploadBackgroundDialog = false">取消</el-button>
        <el-button type="primary" :loading="uploadingBackground" @click="handleUploadBackground">
          确认上传
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  Upload,
  UploadFilled,
  Picture,
  Box,
  Document,
  Setting,
  Check,
  RefreshLeft,
  CircleCheckFilled,
} from '@element-plus/icons-vue'
import type { FormInstance, FormRules, UploadFile, UploadInstance } from 'element-plus'
import type { AssetCategory } from '@/types'
import { useTemplateStore, useAssetStore, useTaskStore } from '@/stores'
import { useApi } from '@/composables/useApi'

const router = useRouter()
const templateStore = useTemplateStore()
const assetStore = useAssetStore()
const taskStore = useTaskStore()
const { call, confirm } = useApi()

// 表单引用
const formRef = ref<FormInstance>()
const bgUploadRef = ref<UploadInstance>()
const loading = ref(false)
const submitting = ref(false)
const uploadingBackground = ref(false)
const showUploadBackgroundDialog = ref(false)
const uploadBackgroundFile = ref<UploadFile | null>(null)

// 表单数据
const formData = ref({
  template_id: '',
  background_asset_id: '',
  object_asset_ids: [] as string[],
  config: {} as Record<string, any>
})

// 表单验证规则
const formRules: FormRules = {
  template_id: [
    { required: true, message: '请选择模板', trigger: 'change' }
  ],
  background_asset_id: [
    { required: true, message: '请选择背景', trigger: 'change' }
  ],
  object_asset_ids: [
    { required: true, message: '请至少选择一个对象', trigger: 'change', type: 'array', min: 1 }
  ]
}

// 计算属性
const templates = computed(() => templateStore.templates)
const backgrounds = computed(() => assetStore.backgrounds)
const currentTemplate = computed(() => templateStore.currentTemplate)
const selectedCategory = ref<AssetCategory | ''>('')

const objectsByCategory = computed(() => {
  const objects = assetStore.objects
  if (!selectedCategory.value) {
    return objects
  }
  return objects.filter(obj => obj.category === selectedCategory.value)
})

const configSchema = computed(() => {
  return currentTemplate.value?.config_schema?.properties || {}
})

const configKeys = computed(() => {
  return Object.keys(configSchema.value)
})

// 类别徽章映射
const getCategoryBadgeClass = (category: AssetCategory) => {
  const map: Record<AssetCategory, string> = {
    smoking: 'status-badge--danger',
    smoke: 'status-badge--warning',
    phone: 'status-badge--info',
    fire: 'status-badge--danger',
    other: 'status-badge--neutral'
  }
  return map[category] || 'status-badge--neutral'
}

const getCategoryText = (category: AssetCategory) => {
  const map: Record<AssetCategory, string> = {
    smoking: '吸烟',
    smoke: '烟雾',
    phone: '手机',
    fire: '火焰',
    other: '其他'
  }
  return map[category] || category
}

// 对象多选切换
const toggleObject = (id: string) => {
  const idx = formData.value.object_asset_ids.indexOf(id)
  if (idx > -1) {
    formData.value.object_asset_ids.splice(idx, 1)
  } else {
    formData.value.object_asset_ids.push(id)
  }
}

// 方法
const handleTemplateChange = async (templateId: string) => {
  await call(() => templateStore.fetchTemplate(templateId))
  // 根据模板配置schema初始化配置数据
  if (currentTemplate.value) {
    const schema = currentTemplate.value.config_schema.properties
    formData.value.config = {}
    Object.keys(schema).forEach(key => {
      formData.value.config[key] = schema[key].default
    })
  }
}

const handleBackgroundFileChange = (file: UploadFile) => {
  uploadBackgroundFile.value = file
}

const handleBackgroundFileRemove = () => {
  uploadBackgroundFile.value = null
}

const resetBackgroundUpload = () => {
  uploadBackgroundFile.value = null
  bgUploadRef.value?.clearFiles()
}

const handleUploadBackground = async () => {
  if (!uploadBackgroundFile.value) {
    await confirm('请先选择要上传的PNG文件', '提示', 'info')
    return
  }

  uploadingBackground.value = true
  const formDataUpload = new FormData()
  formDataUpload.append('file', uploadBackgroundFile.value.raw as File)
  formDataUpload.append('category', 'other')

  const result = await call<{ id: string }>(() => assetStore.uploadAsset(formDataUpload), {
    successMsg: '背景上传成功'
  })
  uploadingBackground.value = false

  if (result) {
    formData.value.background_asset_id = result.id
    showUploadBackgroundDialog.value = false
  }
}

const handleSubmit = async () => {
  if (!formRef.value) return

  try {
    await formRef.value.validate()
    submitting.value = true

    const result = await call<{ id: string }>(
      () => taskStore.createTask({
        template_id: formData.value.template_id,
        background_asset_id: formData.value.background_asset_id,
        object_asset_ids: formData.value.object_asset_ids,
        config: formData.value.config
      }),
      { successMsg: '任务创建成功' }
    )

    if (result) {
      router.push(`/tasks/${result.id}`)
    }
  } catch (error) {
    console.error('Form validation failed:', error)
  } finally {
    submitting.value = false
  }
}

const handleReset = () => {
  formRef.value?.resetFields()
  formData.value.config = {}
  templateStore.currentTemplate = null
}

// 生命周期
onMounted(async () => {
  loading.value = true
  await Promise.all([
    templateStore.fetchTemplates(),
    assetStore.fetchAssets()
  ])
  loading.value = false
})
</script>

<style scoped lang="scss">
.task-create-page {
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

.section-hint {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
}

.section-header__actions {
  display: flex;
  align-items: center;
  gap: var(--space-md);
}

.category-filter {
  width: 180px;
}

.full-width {
  width: 100%;
}

.template-option__name {
  font-weight: var(--font-weight-medium);
}

.template-option__desc {
  float: right;
  color: var(--color-text-tertiary);
  font-size: var(--font-size-xs);
}

.asset-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: var(--space-md);
  width: 100%;
}

.selectable-card {
  position: relative;
  background-color: var(--color-surface);
  border: 1.5px solid var(--color-border);
  border-radius: var(--radius-lg);
  overflow: hidden;
  cursor: pointer;
  transition: all var(--transition-fast);
  display: flex;
  flex-direction: column;
}

.selectable-card:hover {
  border-color: var(--color-primary-lighter);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.selectable-card--active {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 1px var(--color-primary);
}

.selectable-card__preview {
  width: 100%;
  height: 120px;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--color-bg-alt);
  overflow: hidden;
}

.preview-image {
  width: 100%;
  height: 100%;
}

.image-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  color: var(--color-text-tertiary);
  font-size: 36px;
}

.selectable-card__body {
  padding: var(--space-sm) var(--space-md);
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
}

.selectable-card__name {
  font-size: var(--font-size-sm);
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.selectable-card__check {
  position: absolute;
  top: var(--space-xs);
  right: var(--space-xs);
  font-size: 20px;
  color: var(--color-primary);
  background-color: var(--color-surface);
  border-radius: var(--radius-full);
  box-shadow: var(--shadow-sm);
}

.empty-state--inline {
  background-color: var(--color-bg-alt);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-2xl) var(--space-xl);
  width: 100%;
}

.empty-state--inline .empty-state__icon {
  font-size: 36px;
}

.config-section {
  width: 100%;
}

.config-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: var(--space-md) var(--space-lg);
}

.submit-bar {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-md);
  padding: var(--space-lg) 0;
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
    align-items: stretch;
  }

  .asset-grid {
    grid-template-columns: repeat(auto-fill, minmax(130px, 1fr));
  }

  .config-grid {
    grid-template-columns: 1fr;
  }

  .section-header__actions {
    width: 100%;
  }

  .category-filter {
    flex: 1;
    width: auto;
  }

  .submit-bar {
    flex-direction: column-reverse;
  }

  .submit-bar .el-button {
    width: 100%;
  }
}
</style>