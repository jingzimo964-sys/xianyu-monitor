import axios from 'axios';

const apiBaseURL = import.meta.env.VITE_API_BASE_URL || '/api';

const api = axios.create({
  baseURL: apiBaseURL,
  timeout: 10000,
});

const actionApi = axios.create({
  baseURL: apiBaseURL,
  timeout: 90000,
});

export const itemService = {
  getItems: (params = {}) => api.get('/items', { params }).then(res => res.data),
  getStats: () => api.get('/items/stats').then(res => res.data),
  getHits: (limit = 50) => api.get('/items/hits', { params: { limit } }).then(res => res.data),
  deleteItem: (itemId) => api.delete(`/items/${itemId}`).then(res => res.data),
  batchDeleteItems: (itemIds = []) => api.post('/items/batch-delete', { item_ids: itemIds }).then(res => res.data),
  pushItemsToFeishu: (itemIds = []) => actionApi.post('/items/push-to-feishu', { item_ids: itemIds }).then(res => res.data),
};

export const itemProfileService = {
  getItemProfiles: (params = {}) => api.get('/item-profiles', { params }).then(res => res.data),
  reparseItemProfile: (itemId) => actionApi.post(`/item-profiles/${itemId}/reparse`).then(res => res.data),
  deleteItemProfile: (itemId) => api.delete(`/item-profiles/${itemId}`).then(res => res.data),
  batchDeleteItemProfiles: (itemIds = []) => api.post('/item-profiles/batch-delete', { item_ids: itemIds }).then(res => res.data),
};

export const modelAnalyticsService = {
  getModelAnalytics: (params = {}) => api.get('/model-analytics', { params }).then(res => res.data),
  getFilterOptions: () => api.get('/model-analytics/filter-options').then(res => res.data),
  setModelCover: (payload) => api.post('/model-analytics/cover', payload).then(res => res.data),
  clearModelCover: (canonicalModelKey) => api.delete('/model-analytics/cover', {
    params: { canonical_model_key: canonicalModelKey }
  }).then(res => res.data),
};

export const sellerService = {
  getSellers: (params = {}) => api.get('/sellers', { params }).then(res => res.data),
  markColleague: (sellerName, itemCount) => actionApi.post('/sellers/mark-colleague', { sellerName, itemCount }).then(res => res.data),
  unmarkColleague: (sellerName) => actionApi.post('/sellers/unmark-colleague', { sellerName }).then(res => res.data),
};

export const configService = {
  getConfig: () => api.get('/config').then(res => res.data),
  saveConfig: (payload) => api.post('/config', payload).then(res => res.data),
};

export const actionService = {
  performAction: (itemId, actionType, customMessage = '') => actionApi.post('/action/', {
    item_id: itemId,
    action_type: actionType,
    custom_message: customMessage || undefined
  }).then(res => res.data),
  getLogs: (limit = 20) => api.get('/action/logs', { params: { limit } }).then(res => res.data),
};

export const monitorService = {
  getStatus: () => api.get('/monitor/status').then(res => res.data),
  start: () => api.post('/monitor/start', {}, { timeout: 90000 }).then(res => res.data),
  stop: () => api.post('/monitor/stop').then(res => res.data),
  runOnce: () => api.post('/monitor/run-once').then(res => res.data),
  getHistory: (limit = 10) => api.get('/monitor/history', { params: { limit } }).then(res => res.data),
};

export const authService = {
  getStatus: () => api.get('/auth/status').then(res => res.data),
  getAccounts: () => api.get('/auth/accounts').then(res => res.data),
  createLoginSession: (payload) => api.post('/auth/login-sessions', payload).then(res => res.data),
  getLoginSession: (sessionId) => api.get(`/auth/login-sessions/${sessionId}`).then(res => res.data),
  cancelLoginSession: (sessionId) => api.post(`/auth/login-sessions/${sessionId}/cancel`).then(res => res.data),
  activateAccount: (accountId) => api.post(`/auth/accounts/${accountId}/activate`).then(res => res.data),
  deactivateAccount: (accountId) => api.post(`/auth/accounts/${accountId}/deactivate`).then(res => res.data),
  deleteAccount: (accountId) => api.delete(`/auth/accounts/${accountId}`).then(res => res.data),
  checkAccount: (accountId) => actionApi.post(`/auth/accounts/${accountId}/check`).then(res => res.data),
  checkAllAccounts: () => actionApi.post('/auth/accounts/check').then(res => res.data),
  rotateAccounts: () => api.post('/auth/accounts/rotate').then(res => res.data),
  requestFeishuBind: (accountId) => api.post(`/auth/accounts/${accountId}/request-feishu-bind`).then(res => res.data),
  unbindFeishu: (accountId) => api.post(`/auth/accounts/${accountId}/unbind-feishu`).then(res => res.data),
};

export const logService = {
  getLogs: (name = 'monitor', limit = 100) => api.get('/logs', { params: { name, limit } }).then(res => res.data),
};

export default api;
