<template>
  <article class="group flex flex-col h-full overflow-hidden rounded-[28px] border border-slate-200 bg-white/90 shadow-[0_18px_40px_rgba(15,23,42,0.06)] transition-all duration-200 hover:-translate-y-0.5 hover:shadow-[0_24px_48px_rgba(15,23,42,0.1)]">
    <div class="relative h-52 overflow-hidden bg-slate-100 shrink-0">
      <img
        v-if="item.imageUrl"
        :src="item.imageUrl"
        :alt="item.title"
        class="h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
      />
      <div v-else class="flex h-full w-full items-center justify-center text-slate-400">
        <Image class="h-8 w-8" />
      </div>
    </div>

    <div class="space-y-4 p-5 flex-1 flex flex-col">
      <div class="flex items-center justify-between gap-2 mb-2">
        <span class="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
          <Clock3 class="h-3.5 w-3.5 text-slate-400" />
          {{ item.publishTime || '刚刚发布' }}
        </span>
        <div class="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold" :class="scoreColor">
          <Sparkles class="h-3.5 w-3.5" />
          {{ item.aiScore || 0 }} 分
        </div>
      </div>
      <div>
        <h3 class="line-clamp-2 text-base font-semibold leading-7 text-slate-900" :title="item.title">
          {{ item.title }}
        </h3>
        <div class="mt-3 flex items-end gap-2">
          <span class="text-[28px] font-semibold tracking-tight text-rose-500">¥{{ item.price }}</span>
          <span v-if="item.originalPrice" class="pb-1 text-sm text-slate-400 line-through">¥{{ item.originalPrice }}</span>
        </div>
      </div>

      <div class="rounded-2xl border border-blue-100 bg-blue-50/80 p-3">
        <div class="flex items-start gap-2">
          <MessageSquare class="mt-0.5 h-4 w-4 shrink-0 text-blue-500" />
          <div class="min-w-0">
            <p class="text-xs font-medium uppercase tracking-[0.18em] text-blue-500">AI Insight</p>
            <p class="mt-1 line-clamp-2 text-sm leading-6 text-slate-700" :title="item.aiComment">
              {{ item.aiComment || '暂无 AI 评语，建议先查看原帖后再执行动作。' }}
            </p>
          </div>
        </div>
      </div>

      <div class="flex items-center justify-between gap-3 border-t border-slate-100 pt-4 max-sm:flex-col max-sm:items-stretch">
        <a
          v-if="item.url"
          :href="item.url"
          target="_blank"
          rel="noreferrer"
          class="inline-flex items-center gap-1 text-sm font-medium text-slate-500 transition hover:text-slate-900 max-sm:justify-center"
        >
          查看原帖
          <ExternalLink class="h-4 w-4" />
        </a>
        <span v-else class="text-sm text-slate-400 max-sm:text-center">原帖链接缺失</span>

        <div class="flex gap-2 max-sm:grid max-sm:grid-cols-2">
          <button
            class="inline-flex items-center justify-center gap-2 rounded-2xl border border-blue-200 bg-blue-50 px-3.5 py-2 text-sm font-medium text-blue-700 transition hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-60"
            :disabled="busy"
            @click="$emit('bargain', item)"
          >
            <MessageSquareMore class="h-4 w-4" />
            砍价
          </button>
          <button
            class="inline-flex items-center justify-center gap-2 rounded-2xl bg-slate-900 px-3.5 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
            :disabled="busy"
            @click="$emit('lock', item)"
          >
            <LockKeyhole class="h-4 w-4" />
            {{ busy ? '处理中...' : '锁单' }}
          </button>
        </div>
      </div>
    </div>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import {
  Clock3,
  ExternalLink,
  Image,
  LockKeyhole,
  MessageSquare,
  MessageSquareMore,
  Sparkles
} from 'lucide-vue-next'

const props = defineProps({
  item: {
    type: Object,
    required: true,
    default: () => ({
      id: '',
      title: '',
      price: 0,
      originalPrice: null,
      imageUrl: '',
      aiScore: 0,
      aiComment: '',
      publishTime: '',
      url: ''
    })
  },
  busy: {
    type: Boolean,
    default: false
  }
})

defineEmits(['bargain', 'lock'])

const scoreColor = computed(() => {
  if (props.item.aiScore >= 90) return 'text-emerald-600'
  if (props.item.aiScore >= 70) return 'text-blue-600'
  if (props.item.aiScore >= 50) return 'text-amber-500'
  return 'text-slate-500'
})
</script>
