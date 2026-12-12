<template>
  <VChart
    class="h-full w-full"
    :option="option"
    autoresize
  />
</template>

<script setup>
import { use } from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  TooltipComponent
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import VChart from 'vue-echarts'

use([
  BarChart,
  LineChart,
  GridComponent,
  LegendComponent,
  TooltipComponent,
  CanvasRenderer
])

defineProps({
  option: {
    type: Object,
    required: true
  }
})
</script>
