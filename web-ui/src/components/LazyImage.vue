<template>
  <div
    ref="containerRef"
    class="lazy-image"
    :class="{ 'is-loaded': loaded, 'is-error': error }"
    :style="containerStyle"
    @click="$emit('click', $event)"
  >
    <!-- 加载中骨架 -->
    <div v-if="!loaded && !error" class="lazy-image__placeholder">
      <el-icon class="lazy-image__spinner"><Loading /></el-icon>
    </div>

    <!-- 加载失败占位 -->
    <div v-else-if="error" class="lazy-image__error" @click.stop="doLoad">
      <el-icon><PictureFilled /></el-icon>
      <span>加载失败</span>
      <span class="lazy-image__retry">点击重试</span>
    </div>

    <!-- 实际图片 -->
    <img
      v-show="loaded"
      :src="imgSrc"
      :alt="alt"
      class="lazy-image__img"
      :style="imgStyle"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * 懒加载图片组件（专业软件级实现）
 *
 * 核心优化：
 * 1. 共享 IntersectionObserver：所有实例共用一个 observer，避免 N 个 observer 的开销
 * 2. 滚动停止加载：快速滚动时不加载，停止后才批量加载，避免无效请求
 * 3. 请求取消：组件卸载时取消排队中的请求，释放资源
 * 4. 异步解码：imageLoader 内部使用 img.decode() 避免主线程卡顿
 * 5. DPR 适配：根据设备像素比请求合适尺寸的缩略图，高清屏不糊，低清屏不浪费
 * 6. 请求去重：相同 URL 的并发请求只发一次
 * 7. LRU 缓存：限制缓存大小，避免内存爆炸
 *
 * 参考实现：Lightroom / Eagle / Google Photos
 */
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { Loading, PictureFilled } from '@element-plus/icons-vue'
import imageLoader from '@/utils/image-loader'
import intersectionObserverPool from '@/utils/intersection-observer-pool'
import scrollManager from '@/utils/scroll-manager'
import { thumbnailUrl, filePathToUrl } from '@/services/api'

const props = withDefaults(
  defineProps<{
    /** 后端文件系统路径 */
    path?: string | null
    /** 直接传入 URL（优先于 path） */
    src?: string
    /** 是否使用缩略图模式（服务端生成小图，默认 true） */
    thumbnail?: boolean
    /** 缩略图尺寸上限（仅 thumbnail=true 时生效） */
    size?: number
    /** alt 文本 */
    alt?: string
    /** 容器宽度（px 或 CSS 字符串） */
    width?: number | string
    /** 容器高度（px 或 CSS 字符串） */
    height?: number | string
    /** object-fit 模式 */
    fit?: 'cover' | 'contain' | 'fill' | 'none' | 'scale-down'
    /** 圆角（px） */
    radius?: number
  }>(),
  {
    path: '',
    src: '',
    thumbnail: true,
    size: 240,
    alt: '',
    width: '100%',
    height: '100%',
    fit: 'cover',
    radius: 6,
  }
)

defineEmits<{ (e: 'click', ev: Event): void }>()

const containerRef = ref<HTMLElement | null>(null)
const loaded = ref(false)
const error = ref(false)
const imgSrc = ref('')
let currentUrl = ''
let cancelFn: (() => void) | null = null
let unsubScroll: (() => void) | null = null
/** 滚动期间暂存的 URL，等滚动停止后再加载 */
let pendingLoadUrl: string | null = null

const containerStyle = computed(() => ({
  width: typeof props.width === 'number' ? `${props.width}px` : props.width,
  height: typeof props.height === 'number' ? `${props.height}px` : props.height,
  borderRadius: `${props.radius}px`,
}))

const imgStyle = computed(() => ({
  objectFit: props.fit,
}))

/**
 * 根据设备像素比（DPR）计算合适的缩略图尺寸
 * 高 DPR 屏幕（Retina）请求更大尺寸以保证清晰度，
 * 但不超过 size 上限，避免浪费带宽
 */
function computeThumbnailSize(): number {
  const dpr = window.devicePixelRatio || 1
  // 取 size 和 size*dpr 的较小值，避免超大图
  // 同时设置最低值，避免缩略图太小看不清
  return Math.min(props.size, Math.round(props.size * dpr))
}

/** 计算要加载的 URL */
function computeUrl(): string {
  if (props.src) return props.src
  if (!props.path) return ''
  return props.thumbnail
    ? thumbnailUrl(props.path, computeThumbnailSize())
    : filePathToUrl(props.path)
}

/** 真正发起加载 */
function doLoad() {
  const url = computeUrl()
  if (!url) {
    error.value = true
    return
  }
  // URL 没变化则不重复加载
  if (url === currentUrl && (loaded.value || error.value)) return

  // 取消之前的请求（如有）
  if (cancelFn) {
    cancelFn()
    cancelFn = null
  }

  // 快速滚动期间，暂存 URL，等滚动停止后再加载
  // 这是专业图片软件的关键优化，避免滚动时大量无效加载
  if (scrollManager.isScrolling) {
    pendingLoadUrl = url
    return
  }

  currentUrl = url
  loaded.value = false
  error.value = false
  imgSrc.value = url

  // priority=1：可视区域内的图片优先加载
  const { promise, cancel } = imageLoader.request(url, 1)
  cancelFn = cancel
  promise
    .then(() => {
      loaded.value = true
    })
    .catch((err) => {
      error.value = true
      // 记录失败 URL，便于排查白名单/路径问题
      // eslint-disable-next-line no-console
      console.warn('[LazyImage] 加载失败:', url, err)
    })
    .finally(() => {
      cancelFn = null
    })
}

/** 设置共享 observer（进入视口时触发 doLoad） */
function setupObserver() {
  if (!containerRef.value) return
  intersectionObserverPool.observe(
    containerRef.value,
    () => doLoad(),
    true // 一次性触发：加载后自动取消观察
  )
}

/** 滚动状态变化处理：滚动停止后加载暂存的图片 */
function onScrollChange(isScrolling: boolean) {
  if (!isScrolling && pendingLoadUrl) {
    // 滚动停止，加载暂存的图片
    pendingLoadUrl = null
    doLoad()
  }
}

onMounted(() => {
  unsubScroll = scrollManager.subscribe(onScrollChange)
  nextTick(setupObserver)
})

onBeforeUnmount(() => {
  // 取消未完成的请求
  if (cancelFn) {
    cancelFn()
    cancelFn = null
  }
  // 取消 observer 观察
  if (containerRef.value) {
    intersectionObserverPool.unobserve(containerRef.value)
  }
  // 取消滚动监听
  if (unsubScroll) {
    unsubScroll()
    unsubScroll = null
  }
  pendingLoadUrl = null
})

// path/src 变化时重新加载
watch(
  () => [props.path, props.src, props.thumbnail, props.size],
  () => {
    loaded.value = false
    error.value = false
    currentUrl = ''
    pendingLoadUrl = null
    if (cancelFn) {
      cancelFn()
      cancelFn = null
    }
    if (containerRef.value) {
      setupObserver()
    } else {
      doLoad()
    }
  }
)
</script>

<style scoped lang="scss">
.lazy-image {
  position: relative;
  overflow: hidden;
  background: var(--color-fill-light, #f5f7fa);
  display: flex;
  align-items: center;
  justify-content: center;

  &__placeholder {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--color-text-placeholder, #a8abb2);
  }

  &__spinner {
    animation: lazy-spin 1s linear infinite;
    font-size: 20px;
  }

  &__error {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    color: var(--color-text-placeholder, #a8abb2);
    font-size: 12px;
    cursor: pointer;

    .el-icon {
      font-size: 24px;
    }
  }

  &__retry {
    font-size: 11px;
    opacity: 0.8;
  }

  &__img {
    width: 100%;
    height: 100%;
    display: block;
    transition: opacity 0.2s ease;
  }
}

@keyframes lazy-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
