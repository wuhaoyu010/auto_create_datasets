import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { synthesisAPI } from '@/services/api'

export const useSynthesisStore = defineStore('synthesis', () => {
  // 状态
  const projects = ref<any[]>([])
  const currentProject = ref<any>(null)
  const jobs = ref<any[]>([])
  const currentJob = ref<any>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  // 计算属性
  const activeProjects = computed(() =>
    projects.value.filter(p => p.status === 'active')
  )

  const runningJobs = computed(() =>
    jobs.value.filter(j => j.status === 'running')
  )

  // 项目
  async function fetchProjects(status?: string) {
    loading.value = true
    error.value = null
    try {
      const res = await synthesisAPI.projects.list(status)
      projects.value = res?.data ?? res ?? []
    } catch (e: any) {
      error.value = e?.message || '加载项目失败'
      projects.value = []
    } finally {
      loading.value = false
    }
  }

  async function fetchProject(id: string) {
    loading.value = true
    error.value = null
    try {
      const res = await synthesisAPI.projects.get(id)
      currentProject.value = res?.data ?? res
      return currentProject.value
    } catch (e: any) {
      error.value = e?.message || '加载项目失败'
      return null
    } finally {
      loading.value = false
    }
  }

  async function createProject(data: any) {
    const res = await synthesisAPI.projects.create(data)
    const project = res?.data ?? res
    projects.value.unshift(project)
    return project
  }

  async function deleteProject(id: string) {
    await synthesisAPI.projects.delete(id)
    projects.value = projects.value.filter(p => p.project_id !== id)
  }

  async function updateProjectStatus(id: string, status: string) {
    await synthesisAPI.projects.updateStatus(id, status)
    const idx = projects.value.findIndex(p => p.project_id === id)
    if (idx >= 0) projects.value[idx].status = status
  }

  // 作业
  async function fetchJobs(projectId?: string) {
    loading.value = true
    error.value = null
    try {
      const res = await synthesisAPI.jobs.list(projectId)
      jobs.value = res?.data ?? res ?? []
    } catch (e: any) {
      error.value = e?.message || '加载作业失败'
      jobs.value = []
    } finally {
      loading.value = false
    }
  }

  async function fetchJob(id: string) {
    loading.value = true
    error.value = null
    try {
      const res = await synthesisAPI.jobs.get(id)
      currentJob.value = res?.data ?? res
      return currentJob.value
    } catch (e: any) {
      error.value = e?.message || '加载作业失败'
      return null
    } finally {
      loading.value = false
    }
  }

  async function createJob(data: any) {
    const res = await synthesisAPI.jobs.create(data)
    const job = res?.data ?? res
    jobs.value.unshift(job)
    return job
  }

  async function getJobProgress(jobId: string) {
    const res = await synthesisAPI.jobs.getProgress(jobId)
    return res?.data ?? res
  }

  async function runJob(jobId: string) {
    const res = await synthesisAPI.jobs.run(jobId)
    return res?.data ?? res
  }

  async function pauseJob(jobId: string) {
    await synthesisAPI.jobs.pause(jobId)
  }

  async function resumeJob(jobId: string) {
    await synthesisAPI.jobs.resume(jobId)
  }

  return {
    // 状态
    projects,
    currentProject,
    jobs,
    currentJob,
    loading,
    error,
    // 计算属性
    activeProjects,
    runningJobs,
    // 项目操作
    fetchProjects,
    fetchProject,
    createProject,
    deleteProject,
    updateProjectStatus,
    // 作业操作
    fetchJobs,
    fetchJob,
    createJob,
    getJobProgress,
    runJob,
    pauseJob,
    resumeJob,
  }
})
