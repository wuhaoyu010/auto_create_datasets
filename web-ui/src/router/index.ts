import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('@/layouts/AppLayout.vue'),
    children: [
      { path: '', redirect: '/synthesis/projects' },
      // 合成平台
      {
        path: 'synthesis/projects',
        name: 'SynthesisProjects',
        component: () => import('@/pages/synthesis/ProjectList.vue'),
        meta: { title: '项目管理' }
      },
      {
        path: 'synthesis/projects/:id',
        name: 'SynthesisProjectDetail',
        component: () => import('@/pages/synthesis/ProjectDetail.vue'),
        meta: { title: '项目详情' }
      },
      {
        path: 'synthesis/jobs',
        name: 'SynthesisJobs',
        component: () => import('@/pages/synthesis/JobList.vue'),
        meta: { title: '批量作业' }
      },
      {
        path: 'synthesis/jobs/:id',
        name: 'SynthesisJobDetail',
        component: () => import('@/pages/synthesis/JobDetail.vue'),
        meta: { title: '作业详情' }
      },
      {
        path: 'synthesis/review-list',
        name: 'SynthesisReviewList',
        component: () => import('@/pages/synthesis/ReviewList.vue'),
        meta: { title: '审核队列' }
      },
      {
        path: 'synthesis/review/:jobId',
        name: 'SynthesisReview',
        component: () => import('@/pages/synthesis/ReviewQueue.vue'),
        meta: { title: '人工复核' }
      },
      {
        path: 'synthesis/export/:projectId',
        name: 'SynthesisExport',
        component: () => import('@/pages/synthesis/ExportWizard.vue'),
        meta: { title: '数据集导出' }
      },
      // 素材与数据集
      {
        path: 'assets',
        name: 'AssetLibrary',
        component: () => import('@/pages/AssetLibraryPage.vue'),
        meta: { title: '素材库' }
      },
      {
        path: 'datasets',
        name: 'DatasetManagement',
        component: () => import('@/pages/DatasetManagement.vue'),
        meta: { title: '数据集管理' }
      },
      // 任务
      {
        path: 'tasks/create',
        name: 'TaskCreate',
        component: () => import('@/pages/TaskCreatePage.vue'),
        meta: { title: '创建任务' }
      },
      {
        path: 'tasks/batch',
        name: 'BatchTaskCreate',
        component: () => import('@/pages/BatchTaskCreatePage.vue'),
        meta: { title: '批量任务创建' }
      },
      {
        path: 'tasks/:id',
        name: 'TaskDetail',
        component: () => import('@/pages/TaskDetailPage.vue'),
        meta: { title: '任务详情' }
      },
      // 复核队列
      {
        path: 'reviews',
        name: 'ReviewQueue',
        component: () => import('@/pages/ReviewQueuePage.vue'),
        meta: { title: '复核队列' }
      },
      // 灰度发布配置
      {
        path: 'grayscale',
        name: 'GrayscaleConfig',
        component: () => import('@/pages/GrayscaleConfigPage.vue'),
        meta: { title: '灰度发布配置' }
      },
    ]
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

router.beforeEach((to, _from, next) => {
  document.title = (to.meta.title as string) || '数据集合成平台'
  next()
})

export default router
