import type {
  Template,
  Asset,
  AssetCategory,
  AssetSource,
  Task,
  TaskProgress,
  TaskNode,
  ReviewTask,
  ReviewResult,
  PaginatedResponse,
  GrayscaleConfig,
  GrayscaleStats,
  GrayscaleVersionStats,
  GrayscaleDifferences
} from '@/types'

// Mock模板数据
export const mockTemplates: Template[] = [
  {
    id: 'template-1',
    name: '吸烟检测',
    description: '生成包含吸烟行为的合成图像',
    config_schema: {
      type: 'object',
      properties: {
        num_images: {
          type: 'number',
          title: '生成图像数量',
          default: 10,
          minimum: 1,
          maximum: 100
        },
        insert_position: {
          type: 'string',
          title: '插入位置',
          enum: ['random', 'center', 'edge'],
          default: 'random'
        },
        object_size: {
          type: 'number',
          title: '对象大小比例',
          default: 0.3,
          minimum: 0.1,
          maximum: 1.0
        }
      }
    },
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'template-2',
    name: '火焰检测',
    description: '生成包含火焰的合成图像',
    config_schema: {
      type: 'object',
      properties: {
        num_images: {
          type: 'number',
          title: '生成图像数量',
          default: 10,
          minimum: 1,
          maximum: 100
        },
        fire_intensity: {
          type: 'string',
          title: '火焰强度',
          enum: ['low', 'medium', 'high'],
          default: 'medium'
        }
      }
    },
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'template-3',
    name: '手机检测',
    description: '生成包含手机的合成图像',
    config_schema: {
      type: 'object',
      properties: {
        num_images: {
          type: 'number',
          title: '生成图像数量',
          default: 10,
          minimum: 1,
          maximum: 100
        },
        phone_brand: {
          type: 'string',
          title: '手机品牌',
          enum: ['iphone', 'android', 'generic'],
          default: 'generic'
        }
      }
    },
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  }
]

// Mock素材数据
export const mockAssets: Asset[] = [
  {
    id: 'asset-bg-1',
    filename: 'background_office_001.png',
    category: 'other' as AssetCategory,
    source: 'manual_upload' as AssetSource,
    file_url: '/assets/backgrounds/office_001.png',
    thumbnail_url: '/assets/backgrounds/office_001_thumb.png',
    width: 1920,
    height: 1080,
    created_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'asset-bg-2',
    filename: 'background_street_001.png',
    category: 'other' as AssetCategory,
    source: 'manual_upload' as AssetSource,
    file_url: '/assets/backgrounds/street_001.png',
    thumbnail_url: '/assets/backgrounds/street_001_thumb.png',
    width: 1920,
    height: 1080,
    created_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'asset-obj-1',
    filename: 'smoking_person_001.png',
    category: 'smoking' as AssetCategory,
    source: 'cvat_import' as AssetSource,
    file_url: '/assets/objects/smoking_001.png',
    thumbnail_url: '/assets/objects/smoking_001_thumb.png',
    width: 256,
    height: 512,
    created_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'asset-obj-2',
    filename: 'smoking_person_002.png',
    category: 'smoking' as AssetCategory,
    source: 'cvat_import' as AssetSource,
    file_url: '/assets/objects/smoking_002.png',
    thumbnail_url: '/assets/objects/smoking_002_thumb.png',
    width: 256,
    height: 512,
    created_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'asset-obj-3',
    filename: 'fire_001.png',
    category: 'fire' as AssetCategory,
    source: 'cvat_import' as AssetSource,
    file_url: '/assets/objects/fire_001.png',
    thumbnail_url: '/assets/objects/fire_001_thumb.png',
    width: 256,
    height: 256,
    created_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'asset-obj-4',
    filename: 'phone_001.png',
    category: 'phone' as AssetCategory,
    source: 'manual_upload' as AssetSource,
    file_url: '/assets/objects/phone_001.png',
    thumbnail_url: '/assets/objects/phone_001_thumb.png',
    width: 128,
    height: 256,
    created_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'asset-obj-5',
    filename: 'cigarette_smoke_001.png',
    category: 'smoke' as AssetCategory,
    source: 'cvat_import' as AssetSource,
    file_url: '/assets/objects/smoke_001.png',
    thumbnail_url: '/assets/objects/smoke_001_thumb.png',
    width: 256,
    height: 128,
    created_at: '2024-01-01T00:00:00Z'
  }
]

// Mock任务节点
export const mockTaskNodes: TaskNode[] = [
  {
    id: 'node-1',
    name: 'CVAT解析',
    status: 'completed' as TaskNode['status'],
    started_at: '2024-01-01T10:00:00Z',
    completed_at: '2024-01-01T10:01:00Z',
    duration: 60
  },
  {
    id: 'node-2',
    name: 'SAM2分割',
    status: 'completed' as TaskNode['status'],
    started_at: '2024-01-01T10:01:00Z',
    completed_at: '2024-01-01T10:05:00Z',
    duration: 240
  },
  {
    id: 'node-3',
    name: 'LAMA修复',
    status: 'running' as TaskNode['status'],
    started_at: '2024-01-01T10:05:00Z',
    error: undefined
  },
  {
    id: 'node-4',
    name: 'Flux Inpaint',
    status: 'pending' as TaskNode['status']
  },
  {
    id: 'node-5',
    name: 'AnyDoor插入',
    status: 'pending' as TaskNode['status']
  },
  {
    id: 'node-6',
    name: '标签生成',
    status: 'pending' as TaskNode['status']
  },
  {
    id: 'node-7',
    name: 'Qwen3VL审核',
    status: 'pending' as TaskNode['status']
  }
]

// Mock任务进度
export const mockTaskProgress: TaskProgress = {
  task_id: 'task-1',
  status: 'running' as TaskProgress['status'],
  current_node: 'node-3',
  progress_percentage: 35,
  nodes: mockTaskNodes,
  started_at: '2024-01-01T10:00:00Z',
  created_at: '2024-01-01T10:00:00Z'
}

// Mock任务数据
export const mockTasks: Task[] = [
  {
    id: 'task-1',
    template_id: 'template-1',
    template_name: '吸烟检测',
    status: 'running' as Task['status'],
    config: {
      num_images: 10,
      insert_position: 'random',
      object_size: 0.3
    },
    background_asset_id: 'asset-bg-1',
    background_url: '/assets/backgrounds/office_001.png',
    object_asset_ids: ['asset-obj-1', 'asset-obj-2'],
    object_urls: ['/assets/objects/smoking_001.png', '/assets/objects/smoking_002.png'],
    progress: mockTaskProgress,
    created_at: '2024-01-01T10:00:00Z',
    updated_at: '2024-01-01T10:05:00Z'
  },
  {
    id: 'task-2',
    template_id: 'template-2',
    template_name: '火焰检测',
    status: 'completed' as Task['status'],
    config: {
      num_images: 5,
      fire_intensity: 'medium'
    },
    background_asset_id: 'asset-bg-2',
    background_url: '/assets/backgrounds/street_001.png',
    object_asset_ids: ['asset-obj-3'],
    object_urls: ['/assets/objects/fire_001.png'],
    result_url: '/results/task-2/result.zip',
    yolo_url: '/results/task-2/yolo.zip',
    coco_url: '/results/task-2/coco.json',
    synthetic_image_urls: ['/results/task-2/synthetic_001.png', '/results/task-2/synthetic_002.png'],
    progress: {
      task_id: 'task-2',
      status: 'completed',
      progress_percentage: 100,
      nodes: mockTaskNodes.map(n => ({ ...n, status: 'completed' })),
      started_at: '2024-01-01T09:00:00Z',
      completed_at: '2024-01-01T09:30:00Z',
      created_at: '2024-01-01T09:00:00Z'
    },
    created_at: '2024-01-01T09:00:00Z',
    updated_at: '2024-01-01T09:30:00Z'
  },
  {
    id: 'task-3',
    template_id: 'template-1',
    template_name: '吸烟检测',
    status: 'reviewing' as Task['status'],
    config: {
      num_images: 10,
      insert_position: 'random',
      object_size: 0.3
    },
    background_asset_id: 'asset-bg-1',
    background_url: '/assets/backgrounds/office_001.png',
    object_asset_ids: ['asset-obj-1', 'asset-obj-5'],
    object_urls: ['/assets/objects/smoking_001.png', '/assets/objects/smoke_001.png'],
    result_url: '/results/task-3/result.zip',
    yolo_url: '/results/task-3/yolo.zip',
    coco_url: '/results/task-3/coco.json',
    synthetic_image_urls: ['/results/task-3/synthetic_001.png'],
    progress: {
      task_id: 'task-3',
      status: 'reviewing',
      progress_percentage: 100,
      nodes: mockTaskNodes.map(n => ({ ...n, status: 'completed' })),
      started_at: '2024-01-01T08:00:00Z',
      completed_at: '2024-01-01T08:30:00Z',
      created_at: '2024-01-01T08:00:00Z'
    },
    created_at: '2024-01-01T08:00:00Z',
    updated_at: '2024-01-01T08:30:00Z'
  }
]

// Mock审核结果
export const mockReviewResults: ReviewResult[] = [
  {
    task_id: 'task-3',
    score: 45,
    issues: ['插入位置不准确', '烟雾效果不自然'],
    decision: 'pending',
    reviewed_at: undefined,
    reviewer: undefined
  }
]

// Mock审核任务
export const mockReviewTasks: ReviewTask[] = [
  {
    task_id: 'task-3',
    task: mockTasks.find(t => t.id === 'task-3')!,
    review_result: mockReviewResults.find(r => r.task_id === 'task-3')!,
    created_at: '2024-01-01T08:30:00Z'
  }
]

// Mock分页响应
export const mockPaginatedResponse = <T>(items: T[], page = 1, pageSize = 10): PaginatedResponse<T> => ({
  items,
  total: items.length,
  page,
  page_size: pageSize
})

// Mock API响应延迟
export const mockDelay = (ms: number = 500) => new Promise(resolve => setTimeout(resolve, ms))

// Mock API响应包装
export const mockAPIResponse = <T>(data: T, success = true, message?: string) => ({
  success,
  data,
  message
})

// 灰度发布Mock数据（Task 19）
export const mockGrayscaleConfigs: GrayscaleConfig[] = [
  {
    template_name: 'smoking',
    stable_version: 'v1',
    grayscale_version: 'v2',
    percentage: 20,
    enabled: true
  },
  {
    template_name: 'fire',
    stable_version: 'v1',
    grayscale_version: 'v2',
    percentage: 10,
    enabled: true
  },
  {
    template_name: 'phone',
    stable_version: 'v1',
    grayscale_version: 'v2',
    percentage: 5,
    enabled: false
  }
]

export const mockGrayscaleStats: Record<string, GrayscaleStats> = {
  'smoking': {
    template_name: 'smoking',
    v1_stats: {
      total_tasks: 100,
      success_count: 95,
      failure_count: 5,
      success_rate: 95.0,
      avg_duration: 45.2,
      error_count: 3,
      last_updated: new Date().toISOString()
    } as GrayscaleVersionStats,
    v2_stats: {
      total_tasks: 25,
      success_count: 24,
      failure_count: 1,
      success_rate: 96.0,
      avg_duration: 42.5,
      error_count: 1,
      last_updated: new Date().toISOString()
    } as GrayscaleVersionStats,
    differences: {
      success_rate_diff: 1.0,
      avg_duration_diff: -2.7,
      failure_rate_diff: -1.0
    } as GrayscaleDifferences,
    recommendation: 'expand_recommended'
  },
  'fire': {
    template_name: 'fire',
    v1_stats: {
      total_tasks: 50,
      success_count: 45,
      failure_count: 5,
      success_rate: 90.0,
      avg_duration: 50.8,
      error_count: 4,
      last_updated: new Date().toISOString()
    } as GrayscaleVersionStats,
    v2_stats: {
      total_tasks: 8,
      success_count: 7,
      failure_count: 1,
      success_rate: 87.5,
      avg_duration: 52.3,
      error_count: 1,
      last_updated: new Date().toISOString()
    } as GrayscaleVersionStats,
    differences: {
      success_rate_diff: -2.5,
      avg_duration_diff: 1.5,
      failure_rate_diff: 2.5
    } as GrayscaleDifferences,
    recommendation: 'continue_monitoring'
  }
}