import { test, expect } from '@playwright/test'

test.describe('数据集合成平台E2E测试', () => {
  test.beforeEach(async ({ page }) => {
    // 访问首页
    await page.goto('/')
  })

  test('页面导航测试', async ({ page }) => {
    // 检查导航栏是否显示
    await expect(page.locator('.navbar')).toBeVisible()

    // 检查导航菜单项
    await expect(page.locator('text=创建任务')).toBeVisible()
    await expect(page.locator('text=复核队列')).toBeVisible()
    await expect(page.locator('text=素材库')).toBeVisible()

    // 测试导航到各个页面
    await page.click('text=复核队列')
    await expect(page).toHaveURL(/\/reviews/)

    await page.click('text=素材库')
    await expect(page).toHaveURL(/\/assets/)

    await page.click('text=创建任务')
    await expect(page).toHaveURL(/\/tasks\/create/)
  })

  test('任务创建流程测试', async ({ page }) => {
    // 进入任务创建页面
    await page.goto('/tasks/create')
    await expect(page.locator('.task-create-page')).toBeVisible()

    // 等待模板加载
    await page.waitForTimeout(1000)

    // 选择模板
    await page.click('.el-select:has-text("请选择模板")')
    await page.waitForTimeout(500)
    await page.click('text=吸烟检测')

    // 等待模板配置加载
    await page.waitForTimeout(1000)

    // 检查配置参数是否显示
    await expect(page.locator('text=配置参数')).toBeVisible()

    // 填写配置参数
    const numImagesInput = page.locator('input[type="number"]').first()
    await numImagesInput.fill('5')

    // 检查背景选择器
    await expect(page.locator('.asset-selector')).toBeVisible()

    // 检查对象选择器
    await expect(page.locator('.object-selector')).toBeVisible()

    // 检查提交按钮
    await expect(page.locator('button:has-text("创建任务")')).toBeVisible()
  })

  test('素材库页面测试', async ({ page }) => {
    // 进入素材库页面
    await page.goto('/assets')
    await expect(page.locator('.asset-library-page')).toBeVisible()

    // 检查筛选器
    await expect(page.locator('text=类别筛选')).toBeVisible()
    await expect(page.locator('text=来源筛选')).toBeVisible()

    // 测试筛选功能
    await page.click('.el-select:has-text("类别筛选")')
    await page.waitForTimeout(300)
    await page.click('text=吸烟')

    // 等待素材加载
    await page.waitForTimeout(1000)

    // 检查上传按钮
    await expect(page.locator('button:has-text("上传PNG")')).toBeVisible()

    // 检查批量提取按钮
    await expect(page.locator('button:has-text("批量提取CVAT")')).toBeVisible()
  })

  test('复核队列页面测试', async ({ page }) => {
    // 进入复核队列页面
    await page.goto('/reviews')
    await expect(page.locator('.review-queue-page')).toBeVisible()

    // 检查队列列表（可能为空）
    const reviewList = page.locator('.review-list')
    await expect(reviewList).toBeVisible()

    // 检查是否有待审核任务
    const reviewItems = await page.locator('.review-item').count()
    if (reviewItems > 0) {
      // 如果有任务，检查审核按钮
      await expect(page.locator('button:has-text("通过审核")').first()).toBeVisible()
      await expect(page.locator('button:has-text("拒绝审核")').first()).toBeVisible()
      await expect(page.locator('button:has-text("查看详情")').first()).toBeVisible()
    } else {
      // 如果没有任务，检查空状态
      await expect(page.locator('text=当前没有待审核任务')).toBeVisible()
    }
  })

  test('完整流程：创建任务 → 查看详情', async ({ page }) => {
    // 1. 创建任务
    await page.goto('/tasks/create')
    await page.waitForTimeout(1000)

    // 选择模板
    await page.click('.el-select:has-text("请选择模板")')
    await page.waitForTimeout(500)
    await page.click('text=吸烟检测')
    await page.waitForTimeout(1000)

    // 填写配置
    await page.locator('input[type="number"]').first().fill('5')

    // 2. 查看任务详情（假设有任务ID）
    // 由于是Mock数据，我们直接访问一个已存在的任务
    await page.goto('/tasks/task-1')
    await expect(page.locator('.task-detail-page')).toBeVisible()

    // 检查任务信息
    await expect(page.locator('text=任务信息')).toBeVisible()

    // 检查节点执行状态
    await expect(page.locator('text=节点执行状态')).toBeVisible()

    // 检查节点时间轴
    await expect(page.locator('.el-timeline')).toBeVisible()

    // 检查素材信息
    await expect(page.locator('text=素材信息')).toBeVisible()
  })

  test('WebSocket连接测试（模拟）', async ({ page }) => {
    // 进入任务详情页面
    await page.goto('/tasks/task-1')
    await page.waitForTimeout(2000)

    // 由于WebSocket可能未连接（后端API未完成），我们检查模拟进度更新功能
    // 检查页面是否有进度显示
    const progressBar = page.locator('.el-progress')
    await expect(progressBar).toBeVisible()
  })

  test('响应式布局测试', async ({ page }) => {
    // 测试不同屏幕尺寸
    const viewports = [
      { width: 1920, height: 1080, name: 'Desktop' },
      { width: 768, height: 1024, name: 'Tablet' },
      { width: 375, height: 667, name: 'Mobile' }
    ]

    for (const viewport of viewports) {
      await page.setViewportSize({ width: viewport.width, height: viewport.height })

      // 检查导航栏是否正常显示
      await page.goto('/')
      await expect(page.locator('.navbar')).toBeVisible()

      // 检查页面是否正常渲染
      await expect(page.locator('.el-main')).toBeVisible()

      console.log(`${viewport.name} (${viewport.width}x${viewport.height}): OK`)
    }
  })
})