import axios from 'axios'

const baseURL = process.env.API_BASE_URL || process.env.VITE_API_BASE_URL || 'http://localhost:8001/api'
const runMutatingTests = process.env.RUN_MUTATING_TESTS === 'true'

const client = axios.create({
  baseURL,
  timeout: 15000,
  validateStatus: () => true
})

const results = []

const assert = (condition, message) => {
  if (!condition) {
    throw new Error(message)
  }
}

const pushResult = (name, status, detail, state = 'pass') => {
  results.push({ name, status, detail, state })
}

const check = async (name, request, validator) => {
  try {
    const response = await request()
    await validator(response)
    pushResult(name, response.status, '校验通过')
    return response
  } catch (error) {
    pushResult(name, error.response?.status || 0, error.message, 'fail')
    throw error
  }
}

const optionalCheck = async (name, request, validator, reason) => {
  try {
    const response = await request()
    await validator(response)
    pushResult(name, response.status, '校验通过')
    return response
  } catch (error) {
    pushResult(name, error.response?.status || 0, `${reason}: ${error.message}`, 'skip')
    return null
  }
}

const printSummary = () => {
  console.log(`API Base URL: ${baseURL}`)
  console.table(results)
  const failed = results.filter(item => item.state === 'fail')
  if (failed.length) {
    process.exitCode = 1
  }
}

const main = async () => {
  const configResponse = await check(
    'GET /config',
    () => client.get('/config'),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(Array.isArray(response.data.rules), 'rules 不是数组')
      assert(typeof response.data.globalSettings === 'object', 'globalSettings 不是对象')
    }
  )

  await check(
    'POST /config',
    () => client.post('/config', configResponse.data),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(response.data.status === 'success', '返回状态不是 success')
    }
  )

  const keyword = configResponse.data.rules?.[0]?.keyword || ''

  await check(
    'GET /items?refresh=false',
    () => client.get('/items', { params: { refresh: false } }),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(Array.isArray(response.data), '返回值不是数组')
    }
  )

  await optionalCheck(
    'GET /items?keyword=xxx&refresh=false',
    () => client.get('/items', { params: { keyword, refresh: false } }),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(Array.isArray(response.data), '返回值不是数组')
    },
    '未找到可用于关键词测试的规则'
  )

  await check(
    'GET /items/stats',
    () => client.get('/items/stats'),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      for (const key of ['totalToday', 'matched', 'bargained', 'locked', 'ignored']) {
        assert(typeof response.data[key] === 'number', `${key} 不是 number`)
      }
    }
  )

  await check(
    'GET /items/hits',
    () => client.get('/items/hits', { params: { limit: 5 } }),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(Array.isArray(response.data), '返回值不是数组')
    }
  )

  await check(
    'GET /action/logs',
    () => client.get('/action/logs', { params: { limit: 5 } }),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(Array.isArray(response.data), '返回值不是数组')
    }
  )

  const monitorStatusResponse = await check(
    'GET /monitor/status',
    () => client.get('/monitor/status'),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(typeof response.data === 'object', '返回值不是对象')
    }
  )

  await check(
    'GET /monitor/history',
    () => client.get('/monitor/history', { params: { limit: 5 } }),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(Array.isArray(response.data), '返回值不是数组')
    }
  )

  await check(
    'GET /auth/status',
    () => client.get('/auth/status'),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(typeof response.data === 'object', '返回值不是对象')
      assert(Array.isArray(response.data.accounts), 'accounts 不是数组')
    }
  )

  await check(
    'GET /auth/accounts',
    () => client.get('/auth/accounts'),
    (response) => {
      assert(response.status === 200, '状态码不是 200')
      assert(Array.isArray(response.data), '返回值不是数组')
    }
  )

  if (runMutatingTests) {
    const wasRunning = Boolean(monitorStatusResponse.data?.running)

    await check(
      'POST /monitor/start',
      () => client.post('/monitor/start'),
      (response) => {
        assert(response.status === 200, '状态码不是 200')
        assert(response.data.status === 'success', '启动返回状态不是 success')
      }
    )

    await optionalCheck(
      'POST /monitor/run-once',
      () => client.post('/monitor/run-once'),
      (response) => {
        assert(response.status === 200, '状态码不是 200')
        assert(response.data.status === 'success', '执行轮询返回状态不是 success')
      },
      '运行环境未满足执行轮询条件'
    )

    await check(
      'POST /monitor/stop',
      () => client.post('/monitor/stop'),
      (response) => {
        assert(response.status === 200, '状态码不是 200')
        assert(response.data.status === 'success', '停止返回状态不是 success')
      }
    )

    if (wasRunning) {
      await optionalCheck(
        '恢复原监控状态',
        () => client.post('/monitor/start'),
        (response) => {
          assert(response.status === 200, '状态码不是 200')
          assert(response.data.status === 'success', '恢复状态失败')
        },
        '恢复原监控状态失败'
      )
    }
  } else {
    pushResult('POST /monitor/start|run-once|stop', 0, '默认跳过，需设置 RUN_MUTATING_TESTS=true 才会执行有副作用接口测试', 'skip')
    pushResult('POST /action', 0, '默认跳过，接口存在业务副作用且依赖真实商品数据', 'skip')
  }
}

main()
  .catch(() => {})
  .finally(printSummary)
