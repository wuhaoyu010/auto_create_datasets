<template>
  <div class="page-container grayscale-config-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <h1 class="page-title">灰度发布配置</h1>
        <p class="page-subtitle">
          管理模板灰度版本流量分配，对比版本统计指标，辅助灰度发布决策
        </p>
      </div>
      <div class="page-header__right">
        <el-button :loading="loading" @click="refreshData">
          <el-icon><Refresh /></el-icon>
          <span>刷新数据</span>
        </el-button>
      </div>
    </div>

    <!-- 顶部统计卡片 -->
    <div v-if="!loading" class="stat-cards">
      <div class="stat-card">
        <span class="stat-card__label">模板总数</span>
        <span class="stat-card__value">{{ grayscaleConfigs.length }}</span>
      </div>
      <div class="stat-card">
        <span class="stat-card__label">已启用灰度</span>
        <span class="stat-card__value stat-card__value--success">{{ enabledCount }}</span>
      </div>
      <div class="stat-card">
        <span class="stat-card__label">未启用</span>
        <span class="stat-card__value stat-card__value--neutral">{{ disabledCount }}</span>
      </div>
      <div class="stat-card">
        <span class="stat-card__label">平均流量</span>
        <span class="stat-card__value">{{ averagePercentage }}<span class="stat-card__unit">%</span></span>
      </div>
    </div>

    <!-- 模板版本列表 -->
    <el-card class="section-card">
      <template #header>
        <div class="section-card__title">
          <el-icon><List /></el-icon>
          <span>模板版本列表</span>
        </div>
      </template>

      <!-- 骨架屏 -->
      <div v-if="loading" class="table-skeleton">
        <div v-for="i in 4" :key="`row-sk-${i}`" class="skeleton-card table-skeleton__row">
          <el-skeleton :rows="1" animated />
        </div>
      </div>

      <el-table
        v-else
        :data="grayscaleConfigs"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="template_name" label="模板名称" min-width="180" />
        <el-table-column prop="stable_version" label="稳定版本" width="110" />
        <el-table-column prop="grayscale_version" label="灰度版本" width="110" />
        <el-table-column prop="percentage" label="灰度流量" min-width="180">
          <template #default="{ row }">
            <el-progress
              :percentage="row.percentage"
              :color="getProgressColor(row.percentage)"
            />
          </template>
        </el-table-column>
        <el-table-column prop="enabled" label="状态" width="120">
          <template #default="{ row }">
            <span
              class="status-badge"
              :class="row.enabled ? 'status-badge--success' : 'status-badge--neutral'"
            >
              <span class="status-badge__dot"></span>
              {{ row.enabled ? '已启用' : '未启用' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button
              size="small"
              type="primary"
              link
              @click="handleConfigClick(row)"
            >
              <el-icon><Setting /></el-icon>
              配置
            </el-button>
            <el-button
              size="small"
              type="success"
              link
              @click="handleStatsClick(row)"
            >
              <el-icon><DataAnalysis /></el-icon>
              统计对比
            </el-button>
            <el-button
              size="small"
              type="warning"
              link
              @click="handleAutoRecommend(row)"
            >
              <el-icon><MagicStick /></el-icon>
              自动推荐
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 灰度百分比配置对话框 -->
    <el-dialog
      v-model="showConfigDialog"
      title="灰度流量配置"
      width="520px"
    >
      <el-form
        ref="configFormRef"
        :model="configFormData"
        :rules="configFormRules"
        label-width="100px"
        label-position="top"
      >
        <el-form-item label="模板名称">
          <el-input v-model="configFormData.template_name" disabled />
        </el-form-item>
        <div class="dialog-form-row">
          <el-form-item label="稳定版本">
            <el-input v-model="configFormData.stable_version" disabled />
          </el-form-item>
          <el-form-item label="灰度版本">
            <el-input v-model="configFormData.grayscale_version" disabled />
          </el-form-item>
        </div>
        <el-form-item label="灰度流量百分比" prop="percentage">
          <el-slider
            v-model="configFormData.percentage"
            :min="0"
            :max="100"
            show-input
            :marks="{ 0: '0%', 25: '25%', 50: '50%', 75: '75%', 100: '100%' }"
          />
        </el-form-item>
        <el-form-item label="是否启用">
          <el-switch v-model="configFormData.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showConfigDialog = false">取消</el-button>
        <el-button
          type="primary"
          :loading="saving"
          @click="handleSaveConfig"
        >
          保存配置
        </el-button>
      </template>
    </el-dialog>

    <!-- 统计对比对话框 -->
    <el-dialog
      v-model="showStatsDialog"
      title="灰度版本统计对比"
      width="820px"
    >
      <div v-if="currentStats" class="stats-container">
        <!-- 推荐信息 -->
        <el-alert
          :title="getRecommendationTitle(currentStats.recommendation)"
          :type="getRecommendationType(currentStats.recommendation)"
          :description="getRecommendationDescription(currentStats)"
          show-icon
          :closable="false"
          class="stats-alert"
        />

        <!-- 统计对比表格 -->
        <div class="stats-table-wrapper">
          <el-table :data="statsTableData" stripe border>
            <el-table-column prop="metric" label="指标" width="200" />
            <el-table-column label="稳定版本(v1)">
              <template #default="{ row }">
                <span class="metric-value">{{ row.v1_value }}</span>
              </template>
            </el-table-column>
            <el-table-column label="灰度版本(v2)">
              <template #default="{ row }">
                <span class="metric-value">{{ row.v2_value }}</span>
              </template>
            </el-table-column>
            <el-table-column label="差异">
              <template #default="{ row }">
                <span :class="getDiffClass(row.diff)">
                  {{ formatDiff(row.diff) }}
                </span>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <!-- 成功率对比 -->
        <div class="chart-section">
          <h4 class="chart-section__title">成功率对比</h4>
          <div class="chart-rows">
            <div class="chart-row">
              <span class="chart-row__label">v1</span>
              <div class="chart-row__bar-wrap">
                <div class="chart-bar chart-bar--success-rate">
                  <div
                    class="chart-bar__fill"
                    :style="{
                      width: `${currentStats.v1_stats.success_rate}%`,
                      backgroundColor: getSuccessRateColor(currentStats.v1_stats.success_rate)
                    }"
                  >
                    <span class="chart-bar__text">{{ currentStats.v1_stats.success_rate.toFixed(2) }}%</span>
                  </div>
                </div>
              </div>
            </div>
            <div class="chart-row">
              <span class="chart-row__label">v2</span>
              <div class="chart-row__bar-wrap">
                <div class="chart-bar chart-bar--success-rate">
                  <div
                    class="chart-bar__fill"
                    :style="{
                      width: `${currentStats.v2_stats.success_rate}%`,
                      backgroundColor: getSuccessRateColor(currentStats.v2_stats.success_rate)
                    }"
                  >
                    <span class="chart-bar__text">{{ currentStats.v2_stats.success_rate.toFixed(2) }}%</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 平均执行时长对比 -->
        <div class="chart-section">
          <h4 class="chart-section__title">平均执行时长对比（秒）</h4>
          <div class="chart-rows">
            <div class="chart-row">
              <span class="chart-row__label">v1</span>
              <div class="chart-row__bar-wrap">
                <div class="chart-bar chart-bar--duration">
                  <div
                    class="chart-bar__fill chart-bar__fill--info"
                    :style="{ width: `${getDurationBarWidth(currentStats.v1_stats.avg_duration)}%` }"
                  >
                    <span class="chart-bar__text">{{ currentStats.v1_stats.avg_duration.toFixed(2) }}s</span>
                  </div>
                </div>
              </div>
            </div>
            <div class="chart-row">
              <span class="chart-row__label">v2</span>
              <div class="chart-row__bar-wrap">
                <div class="chart-bar chart-bar--duration">
                  <div
                    class="chart-bar__fill chart-bar__fill--info"
                    :style="{ width: `${getDurationBarWidth(currentStats.v2_stats.avg_duration)}%` }"
                  >
                    <span class="chart-bar__text">{{ currentStats.v2_stats.avg_duration.toFixed(2) }}s</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="showStatsDialog = false">关闭</el-button>
        <el-button
          v-if="currentStats && canPerformAction(currentStats.recommendation)"
          type="primary"
          :loading="applying"
          @click="handleApplyRecommendation"
        >
          应用推荐
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import {
  Refresh,
  List,
  Setting,
  DataAnalysis,
  MagicStick,
} from '@element-plus/icons-vue'
import type {
  GrayscaleConfig,
  GrayscaleStats,
  GrayscaleUpdateRequest
} from '@/types'
import {
  mockGrayscaleConfigs,
  mockGrayscaleStats,
  mockDelay
} from '@/services/mock'
import { useApi } from '@/composables/useApi'

const { confirm } = useApi()

// 状态管理
const loading = ref(false)
const saving = ref(false)
const applying = ref(false)
const grayscaleConfigs = ref<GrayscaleConfig[]>([])
const showConfigDialog = ref(false)
const showStatsDialog = ref(false)
const currentConfig = ref<GrayscaleConfig | null>(null)
const currentStats = ref<GrayscaleStats | null>(null)
const configFormRef = ref<FormInstance>()

// 统计数据
const enabledCount = computed(() => grayscaleConfigs.value.filter(c => c.enabled).length)
const disabledCount = computed(() => grayscaleConfigs.value.filter(c => !c.enabled).length)
const averagePercentage = computed(() => {
  if (grayscaleConfigs.value.length === 0) return '0'
  const sum = grayscaleConfigs.value.reduce((acc, c) => acc + c.percentage, 0)
  return (sum / grayscaleConfigs.value.length).toFixed(0)
})

// 表单数据
const configFormData = ref({
  template_name: '',
  stable_version: '',
  grayscale_version: '',
  percentage: 0,
  enabled: false
})

// 表单验证规则
const configFormRules: FormRules = {
  percentage: [
    {
      type: 'number',
      min: 0,
      max: 100,
      message: '灰度流量百分比必须在0-100之间',
      trigger: 'blur'
    }
  ]
}

// 统计对比表格数据
const statsTableData = computed(() => {
  if (!currentStats.value) return []

  const stats = currentStats.value
  return [
    {
      metric: '总任务数',
      v1_value: stats.v1_stats.total_tasks,
      v2_value: stats.v2_stats.total_tasks,
      diff: stats.v2_stats.total_tasks - stats.v1_stats.total_tasks
    },
    {
      metric: '成功任务数',
      v1_value: stats.v1_stats.success_count,
      v2_value: stats.v2_stats.success_count,
      diff: stats.v2_stats.success_count - stats.v1_stats.success_count
    },
    {
      metric: '失败任务数',
      v1_value: stats.v1_stats.failure_count,
      v2_value: stats.v2_stats.failure_count,
      diff: stats.v2_stats.failure_count - stats.v1_stats.failure_count
    },
    {
      metric: '成功率 (%)',
      v1_value: stats.v1_stats.success_rate.toFixed(2),
      v2_value: stats.v2_stats.success_rate.toFixed(2),
      diff: stats.differences.success_rate_diff.toFixed(2)
    },
    {
      metric: '平均执行时长 (秒)',
      v1_value: stats.v1_stats.avg_duration.toFixed(2),
      v2_value: stats.v2_stats.avg_duration.toFixed(2),
      diff: stats.differences.avg_duration_diff.toFixed(2)
    },
    {
      metric: '错误数',
      v1_value: stats.v1_stats.error_count,
      v2_value: stats.v2_stats.error_count,
      diff: stats.v2_stats.error_count - stats.v1_stats.error_count
    }
  ]
})

// 方法：获取进度条颜色
const getProgressColor = (percentage: number) => {
  if (percentage === 0) return 'var(--color-text-tertiary)'
  if (percentage < 25) return 'var(--color-success)'
  if (percentage < 50) return 'var(--color-warning)'
  if (percentage < 75) return 'var(--color-danger)'
  return 'var(--color-info)'
}

// 方法：获取推荐标题
const getRecommendationTitle = (recommendation: string) => {
  const titles: Record<string, string> = {
    'expand_recommended': '建议扩大灰度流量',
    'promote_recommended': '建议提升为稳定版本',
    'rollback_recommended': '建议回滚到稳定版本',
    'continue_monitoring': '继续监控',
    'insufficient_samples': '样本数不足'
  }
  return titles[recommendation] || '未知推荐'
}

// 方法：获取推荐类型
const getRecommendationType = (recommendation: string): 'success' | 'warning' | 'error' | 'info' => {
  const types: Record<string, 'success' | 'warning' | 'error' | 'info'> = {
    'expand_recommended': 'success',
    'promote_recommended': 'success',
    'rollback_recommended': 'error',
    'continue_monitoring': 'info',
    'insufficient_samples': 'warning'
  }
  return types[recommendation] || 'info'
}

// 方法：获取推荐描述
const getRecommendationDescription = (stats: GrayscaleStats) => {
  const baseDesc = `v1版本成功率: ${stats.v1_stats.success_rate.toFixed(2)}%, v2版本成功率: ${stats.v2_stats.success_rate.toFixed(2)}%`

  const descMap: Record<string, string> = {
    'expand_recommended': `${baseDesc}。灰度版本表现优秀，建议扩大灰度流量到50%。`,
    'promote_recommended': `${baseDesc}。灰度版本显著优于稳定版本，建议提升为稳定版本。`,
    'rollback_recommended': `${baseDesc}。灰度版本失败率过高，建议立即回滚到稳定版本。`,
    'continue_monitoring': `${baseDesc}。数据正常，建议继续监控。`,
    'insufficient_samples': `${baseDesc}。灰度版本样本数不足${stats.v2_stats.total_tasks}个，建议继续收集数据。`
  }
  return descMap[stats.recommendation] || baseDesc
}

// 方法：获取差异样式类
const getDiffClass = (diff: number | string) => {
  const numDiff = parseFloat(diff as string)
  if (numDiff > 0) return 'diff-positive'
  if (numDiff < 0) return 'diff-negative'
  return 'diff-neutral'
}

// 方法：格式化差异显示
const formatDiff = (diff: number | string) => {
  const numDiff = parseFloat(diff as string)
  if (numDiff > 0) return `+${diff}`
  return `${diff}`
}

// 方法：获取成功率颜色
const getSuccessRateColor = (rate: number) => {
  if (rate >= 95) return 'var(--color-success)'
  if (rate >= 85) return 'var(--color-warning)'
  return 'var(--color-danger)'
}

// 方法：获取时长条宽度
const getDurationBarWidth = (duration: number) => {
  const maxDuration = 100 // 假设最大时长为100秒
  return Math.min((duration / maxDuration) * 100, 100)
}

// 方法：是否可以执行推荐操作
const canPerformAction = (recommendation: string) => {
  return recommendation === 'expand_recommended' ||
         recommendation === 'promote_recommended' ||
         recommendation === 'rollback_recommended'
}

// 方法：刷新数据
const refreshData = async () => {
  loading.value = true
  await mockDelay(500)
  grayscaleConfigs.value = mockGrayscaleConfigs
  loading.value = false
  ElMessage.success('数据已刷新')
}

// 方法：打开配置对话框
const handleConfigClick = (config: GrayscaleConfig) => {
  currentConfig.value = config
  configFormData.value = {
    template_name: config.template_name,
    stable_version: config.stable_version,
    grayscale_version: config.grayscale_version,
    percentage: config.percentage,
    enabled: config.enabled
  }
  showConfigDialog.value = true
}

// 方法：打开统计对比对话框
const handleStatsClick = async (config: GrayscaleConfig) => {
  currentConfig.value = config
  loading.value = true
  await mockDelay(300)

  const stats = mockGrayscaleStats[config.template_name]
  if (stats) {
    currentStats.value = stats
    showStatsDialog.value = true
  } else {
    ElMessage.warning('该模板暂无统计数据')
  }

  loading.value = false
}

// 方法：自动推荐
const handleAutoRecommend = async (config: GrayscaleConfig) => {
  currentConfig.value = config
  loading.value = true
  await mockDelay(500)

  const stats = mockGrayscaleStats[config.template_name]
  if (!stats) {
    ElMessage.warning('该模板暂无统计数据，无法生成推荐')
    loading.value = false
    return
  }

  // 根据推荐自动调整配置
  const recommendation = stats.recommendation
  let newPercentage = config.percentage
  let message = ''

  if (recommendation === 'expand_recommended') {
    newPercentage = Math.min(config.percentage + 30, 100)
    message = `灰度版本表现优秀，建议将流量从${config.percentage}%扩大到${newPercentage}%`
  } else if (recommendation === 'rollback_recommended') {
    newPercentage = 0
    message = `灰度版本失败率过高，建议立即回滚，流量设置为0%`
  } else if (recommendation === 'promote_recommended') {
    newPercentage = 100
    message = `灰度版本显著优于稳定版本，建议提升为稳定版本，流量设置为100%`
  } else if (recommendation === 'insufficient_samples') {
    message = `样本数不足，建议继续收集数据`
    loading.value = false
    ElMessage.info(message)
    return
  } else {
    message = `继续监控当前配置`
    loading.value = false
    ElMessage.info(message)
    return
  }

  loading.value = false

  // 确认操作
  const ok = await confirm(message, '自动推荐操作', 'warning')
  if (!ok) {
    ElMessage.info('已取消操作')
    return
  }

  // 更新配置
  const index = grayscaleConfigs.value.findIndex(c => c.template_name === config.template_name)
  if (index > -1) {
    grayscaleConfigs.value[index].percentage = newPercentage
    ElMessage.success(`已将${config.template_name}的灰度流量更新为${newPercentage}%`)
  }
}

// 方法：保存配置
const handleSaveConfig = async () => {
  if (!configFormRef.value) return

  await configFormRef.value.validate(async (valid) => {
    if (!valid) {
      ElMessage.error('表单验证失败')
      return
    }

    const request: GrayscaleUpdateRequest = {
      template_name: configFormData.value.template_name,
      percentage: configFormData.value.percentage
    }

    saving.value = true
    await mockDelay(500)

    // 更新本地数据
    const index = grayscaleConfigs.value.findIndex(
      c => c.template_name === request.template_name
    )
    if (index > -1) {
      grayscaleConfigs.value[index].percentage = request.percentage
      grayscaleConfigs.value[index].enabled = configFormData.value.enabled
      ElMessage.success('配置已更新')
    }

    showConfigDialog.value = false
    saving.value = false
  })
}

// 方法：应用推荐
const handleApplyRecommendation = async () => {
  if (!currentStats.value || !currentConfig.value) return

  const recommendation = currentStats.value.recommendation
  let newPercentage = currentConfig.value.percentage

  if (recommendation === 'expand_recommended') {
    newPercentage = Math.min(currentConfig.value.percentage + 30, 100)
  } else if (recommendation === 'rollback_recommended') {
    newPercentage = 0
  } else if (recommendation === 'promote_recommended') {
    newPercentage = 100
  }

  const ok = await confirm(
    `确认将${currentConfig.value.template_name}的灰度流量从${currentConfig.value.percentage}%更新为${newPercentage}%？`,
    '应用推荐',
    'warning'
  )
  if (!ok) {
    ElMessage.info('已取消操作')
    return
  }

  applying.value = true
  await mockDelay(500)

  const index = grayscaleConfigs.value.findIndex(
    c => c.template_name === currentConfig.value!.template_name
  )
  if (index > -1) {
    grayscaleConfigs.value[index].percentage = newPercentage
    ElMessage.success('推荐已应用')
  }

  showStatsDialog.value = false
  applying.value = false
}

// 生命周期：加载初始数据
onMounted(async () => {
  await refreshData()
})
</script>

<style scoped lang="scss">
.grayscale-config-page {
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

.page-header__right {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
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

.stat-card__value--success {
  color: var(--color-success);
}

.stat-card__value--neutral {
  color: var(--color-text-tertiary);
}

.stat-card__unit {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-tertiary);
  margin-left: var(--space-xs);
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

/* 表格骨架屏 */
.table-skeleton {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.table-skeleton__row {
  padding: var(--space-md) var(--space-lg);
}

/* 对话框表单 */
.dialog-form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-lg);
}

/* 统计对比容器 */
.stats-container {
  display: flex;
  flex-direction: column;
  gap: var(--space-xl);
}

.stats-alert {
  margin-bottom: 0;
}

.stats-table-wrapper {
  margin-top: var(--space-sm);
}

.metric-value {
  font-weight: var(--font-weight-medium);
  color: var(--color-text-primary);
}

.diff-positive {
  color: var(--color-success);
  font-weight: var(--font-weight-semibold);
}

.diff-negative {
  color: var(--color-danger);
  font-weight: var(--font-weight-semibold);
}

.diff-neutral {
  color: var(--color-text-tertiary);
  font-weight: var(--font-weight-medium);
}

/* 图表区 */
.chart-section {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.chart-section__title {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.chart-rows {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.chart-row {
  display: flex;
  align-items: center;
  gap: var(--space-md);
}

.chart-row__label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
  min-width: 32px;
}

.chart-row__bar-wrap {
  flex: 1;
  min-width: 0;
}

.chart-bar {
  width: 100%;
  height: 28px;
  background-color: var(--color-bg-alt);
  border-radius: var(--radius-full);
  overflow: hidden;
}

.chart-bar__fill {
  height: 100%;
  border-radius: var(--radius-full);
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding: 0 var(--space-md);
  min-width: 60px;
  transition: width var(--transition-base);
  background-color: var(--color-primary);
}

.chart-bar__fill--info {
  background-color: var(--color-info);
}

.chart-bar__text {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  color: var(--color-surface);
  white-space: nowrap;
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

  .dialog-form-row {
    grid-template-columns: 1fr;
  }

  .chart-row {
    flex-direction: column;
    align-items: stretch;
    gap: var(--space-xs);
  }

  .chart-row__label {
    min-width: 0;
  }
}
</style>
