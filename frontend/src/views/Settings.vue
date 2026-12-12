<template>
  <div>
    <el-row :gutter="16">
      <el-col :xs="24" :xl="24">
        <el-card class="glass-card" shadow="hover">
          <div style="max-width: 760px;">
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
              <el-tag type="primary" round>配置中心</el-tag>
              <el-tag type="success" effect="light" round>规则配置</el-tag>
            </div>
            <h2 class="section-title" style="margin-top: 16px;">系统设置</h2>
            <p class="section-subtitle">
              监控规则改为折叠卡片管理，支持弹窗新增与单条展开编辑，减少页面堆叠长度并保持现有业务字段与提交 payload 不变。
            </p>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :xs="24" :xl="15">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <template #header>
            <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
              <div>
                <div class="section-title" style="font-size: 18px;">监控规则配置</div>
                <div class="section-subtitle">建议为每条规则设置清晰价格边界、排除词和自动动作，降低误判与无效动作。</div>
              </div>
              <el-button type="primary" @click="openAddRuleDialog">
                <el-icon><Plus /></el-icon>
                新增规则
              </el-button>
            </div>
          </template>

          <el-alert
            v-if="loadError"
            title="配置加载失败，当前显示的可能不是最新配置。"
            type="warning"
            :closable="false"
            show-icon
            style="margin-bottom: 16px;"
          />

          <el-empty v-if="!keywordRules.length" description="还没有监控规则，点击右上角按钮新增。" />

          <el-space v-else direction="vertical" fill style="width: 100%;">
            <el-card
              v-for="(rule, index) in keywordRules"
              :key="rule.clientKey"
              shadow="never"
              class="rule-card"
              :class="{ 'rule-card--expanded': expandedRuleKey === rule.clientKey }"
            >
              <template #header>
                <div class="rule-card-header">
                  <div class="rule-card-main">
                    <el-avatar shape="square" :size="42" class="rule-card-index">
                      {{ String(index + 1).padStart(2, '0') }}
                    </el-avatar>
                    <div class="rule-card-content">
                      <div class="rule-card-title">
                        <span class="rule-card-name">{{ rule.keyword || `未命名规则 ${index + 1}` }}</span>
                        <el-tag :type="rule.isActive !== false ? 'success' : 'info'" effect="light" round>
                          {{ rule.isActive !== false ? '启用中' : '已停用' }}
                        </el-tag>
                      </div>
                      <div class="section-subtitle rule-card-subtitle">设置关键词、价格区间与自动处理策略</div>
                      <div class="rule-card-summary">
                        <el-tag effect="plain" round>{{ formatPriceRange(rule) }}</el-tag>
                        <el-tag effect="plain" round>{{ formatPublishTime(rule.publishTimeFilter) }}</el-tag>
                        <el-tag type="warning" effect="plain" round>{{ formatActions(rule) }}</el-tag>
                        <el-tag v-if="rule.exclude?.trim()" type="danger" effect="plain" round>
                          排除词: {{ rule.exclude }}
                        </el-tag>
                      </div>
                    </div>
                  </div>
                  <div class="rule-card-actions">
                    <div class="rule-card-icon-actions">
                      <el-button
                        circle
                        class="rule-action-button"
                        :title="expandedRuleKey === rule.clientKey ? '收起' : '展开'"
                        @click="toggleRuleExpanded(rule.clientKey)"
                      >
                        <el-icon>
                          <ArrowUp v-if="expandedRuleKey === rule.clientKey" />
                          <ArrowDown v-else />
                        </el-icon>
                      </el-button>
                      <el-button
                        circle
                        type="danger"
                        plain
                        class="rule-action-button"
                        title="删除"
                        @click="removeRule(index)"
                      >
                        <el-icon><Delete /></el-icon>
                      </el-button>
                    </div>
                    <el-switch v-model="rule.isActive" inline-prompt active-text="启用" inactive-text="停用" />
                  </div>
                </div>
              </template>

              <el-collapse-transition>
                <div v-if="expandedRuleKey === rule.clientKey" class="rule-card-body">
                  <el-form label-position="top">
                    <el-row :gutter="16">
                      <el-col :xs="24" :md="12">
                        <el-form-item label="监控关键词">
                          <el-input v-model="rule.keyword" placeholder="例如：iPhone 15 Pro" clearable />
                        </el-form-item>
                      </el-col>
                      <el-col :xs="24" :md="12">
                        <el-form-item label="排除词">
                          <el-input v-model="rule.exclude" placeholder="例如：扩容, 碎屏, 伊拉克" clearable />
                        </el-form-item>
                      </el-col>
                      <el-col :xs="24" :md="12">
                        <el-form-item label="最低价">
                          <el-input-number v-model="rule.minPrice" :min="0" :precision="0" controls-position="right" style="width: 100%;" />
                        </el-form-item>
                      </el-col>
                      <el-col :xs="24" :md="12">
                        <el-form-item label="最高价">
                          <el-input-number v-model="rule.maxPrice" :min="0" :precision="0" controls-position="right" style="width: 100%;" />
                        </el-form-item>
                      </el-col>
                      <el-col :xs="24" :md="12">
                        <el-form-item label="发布时间">
                          <el-select v-model="rule.publishTimeFilter" style="width: 100%;">
                            <el-option label="1天内" value="1d" />
                            <el-option label="3天内" value="3d" />
                            <el-option label="7天内" value="7d" />
                            <el-option label="14天内" value="14d" />
                          </el-select>
                        </el-form-item>
                      </el-col>
                      <el-col :xs="24" :md="12">
                        <el-form-item label="锁单策略">
                          <el-select v-model="rule.lockStrategy" style="width: 100%;" @change="handleRuleActionsChange(rule)">
                            <el-option label="关闭锁单" value="off" />
                            <el-option label="仅个人卖家锁单" value="personal" />
                            <el-option label="仅同行锁单" value="colleague" />
                            <el-option label="全部锁单" value="all" />
                          </el-select>
                        </el-form-item>
                      </el-col>
                      <el-col :xs="24" :md="12">
                        <el-form-item label="自动动作">
                          <el-checkbox-group v-model="rule.actions" @change="handleRuleActionsChange(rule)">
                            <el-space wrap>
                              <el-checkbox label="notify">仅推送</el-checkbox>
                              <el-checkbox label="bargain">AI 自动砍价</el-checkbox>
                            </el-space>
                          </el-checkbox-group>
                          <div class="section-subtitle">可多选；若未选择自动动作，系统默认仅推送通知。</div>
                        </el-form-item>
                      </el-col>
                    </el-row>
                  </el-form>
                </div>
              </el-collapse-transition>
            </el-card>
          </el-space>
        </el-card>
      </el-col>

      <el-col :xs="24" :xl="9">
        <el-space direction="vertical" fill style="width: 100%;">
          <el-card class="glass-card" shadow="hover">
            <template #header>
              <div>
                <div class="section-title" style="font-size: 18px;">配置项</div>
                <div class="section-subtitle">集中维护轮询频率、AI Provider 与通知通道。</div>
              </div>
            </template>

            <div class="settings-subsection settings-subsection--first">
              <button
                type="button"
                class="settings-subsection-toggle"
                @click="toggleSettingsSection('globalConfig')"
              >
                <div>
                  <div class="section-title" style="font-size: 18px;">全局配置</div>
                  <div class="section-subtitle">集中维护轮询频率与 AI Provider。</div>
                </div>
                <el-icon class="settings-section-toggle__icon">
                  <ArrowUp v-if="settingsSectionExpanded.globalConfig" />
                  <ArrowDown v-else />
                </el-icon>
              </button>
              <el-collapse-transition>
                <div v-if="settingsSectionExpanded.globalConfig" class="settings-subsection-body">
                  <el-form label-position="top">
                    <el-form-item label="轮询频率（秒）">
                      <el-input-number
                        v-model="globalSettings.interval"
                        :min="3"
                        :max="600"
                        controls-position="right"
                        style="width: 100%;"
                      />
                      <div class="section-subtitle">建议设置在 5-10 秒之间，兼顾抓取实时性与风控稳定性。</div>
                    </el-form-item>

                    <el-form-item label="搜索抓取页数">
                      <el-input-number
                        v-model="globalSettings.searchPageCount"
                        :min="1"
                        :max="30"
                        controls-position="right"
                        style="width: 100%;"
                      />
                      <div class="section-subtitle">按页顺序抓取搜索结果，设为 5 表示从第一页抓到第五页；每个关键词只抓一轮，然后进入下一条规则。</div>
                    </el-form-item>

                    <el-form-item label="自动监控最长运行时长（分钟）">
                      <el-input-number
                        v-model="globalSettings.monitorAutoStopMinutes"
                        :min="0"
                        :max="1440"
                        controls-position="right"
                        style="width: 100%;"
                      />
                      <div class="section-subtitle">达到该时长后，本轮自动监控会自动结束；设为 0 表示不自动停止。</div>
                    </el-form-item>

                    <el-form-item label="AI 服务商">
                      <el-select v-model="globalSettings.aiProvider" style="width: 100%;">
                        <el-option label="小米 MiMo（OpenAI 兼容）" value="xiaomi" />
                        <el-option label="DeepSeek" value="deepseek" />
                        <el-option label="本地规则" value="local" />
                      </el-select>
                    </el-form-item>

                    <template v-if="globalSettings.aiProvider === 'xiaomi'">
                      <el-form-item label="小米 MiMo API Key">
                        <el-input v-model="globalSettings.zhipuKey" type="password" show-password placeholder="请输入小米 MiMo API Key" />
                      </el-form-item>
                      <el-form-item label="小米模型">
                        <el-select v-model="globalSettings.zhipuModel" style="width: 100%;">
                          <el-option label="mimo-v2.5-pro" value="mimo-v2.5-pro" />
                          <el-option label="mimo-v2.5" value="mimo-v2.5" />
                          <el-option label="mimo-v2.5-tts-voiceclone" value="mimo-v2.5-tts-voiceclone" />
                          <el-option label="mimo-v2.5-tts-voicedesign" value="mimo-v2.5-tts-voicedesign" />
                          <el-option label="mimo-v2.5-tts" value="mimo-v2.5-tts" />
                          <el-option label="mimo-v2-pro" value="mimo-v2-pro" />
                          <el-option label="mimo-v2-omni" value="mimo-v2-omni" />
                          <el-option label="mimo-v2-tts" value="mimo-v2-tts" />
                        </el-select>
                      </el-form-item>
                    </template>

                    <el-form-item v-if="globalSettings.aiProvider === 'deepseek'" label="DeepSeek API Key">
                      <el-input v-model="globalSettings.deepseekKey" type="password" show-password placeholder="sk-..." />
                    </el-form-item>
                  </el-form>
                </div>
              </el-collapse-transition>
            </div>

            <div class="settings-subsection">
              <button
                type="button"
                class="settings-subsection-toggle"
                @click="toggleSettingsSection('colleagueRecognition')"
              >
                <div>
                  <div class="settings-subsection-title">同行识别</div>
                  <div class="section-subtitle">配置卖家昵称关键词，命中后可直接识别为同行。</div>
                </div>
                <el-icon class="settings-section-toggle__icon">
                  <ArrowUp v-if="settingsSectionExpanded.colleagueRecognition" />
                  <ArrowDown v-else />
                </el-icon>
              </button>
              <el-collapse-transition>
                <div v-if="settingsSectionExpanded.colleagueRecognition" class="settings-subsection-body">
                  <el-form label-position="top">
                    <el-form-item label="同行昵称关键词">
                      <el-input
                        v-model="globalSettings.colleagueSellerNameKeywords"
                        type="textarea"
                        :rows="3"
                        placeholder="例如：二奢, 名表, 奢品"
                        clearable
                      />
                      <div class="section-subtitle">
                        卖家昵称包含这些关键词时会自动识别为同行；支持逗号或换行分隔。
                      </div>
                    </el-form-item>
                  </el-form>
                </div>
              </el-collapse-transition>
            </div>

            <div class="settings-subsection">
              <button
                type="button"
                class="settings-subsection-toggle"
                @click="toggleSettingsSection('feishuPush')"
              >
                <span class="settings-subsection-title">飞书推送</span>
                <el-icon class="settings-section-toggle__icon">
                  <ArrowUp v-if="settingsSectionExpanded.feishuPush" />
                  <ArrowDown v-else />
                </el-icon>
              </button>
              <el-collapse-transition>
                <div v-if="settingsSectionExpanded.feishuPush" class="settings-subsection-body">
                  <el-form label-position="top">
                    <el-form-item label="飞书 / 钉钉 Webhook URL">
                      <el-input v-model="globalSettings.webhook" placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..." clearable />
                    </el-form-item>

                    <el-form-item label="启用飞书卡片推送">
                      <el-switch
                        v-model="globalSettings.feishuEnabled"
                        inline-prompt
                        active-text="启用"
                        inactive-text="关闭"
                      />
                      <div class="section-subtitle">启用后，系统会优先使用飞书应用消息能力向指定会话推送卡片。</div>
                    </el-form-item>

                    <el-form-item label="卡片按钮权限控制">
                      <el-switch
                        v-model="globalSettings.feishuCardActionPermissionEnabled"
                        inline-prompt
                        active-text="开启"
                        inactive-text="关闭"
                      />
                      <div class="section-subtitle">开启时仅已绑定的飞书 owner 可点击执行卡片按钮；关闭时群内成员都可点击使用，权限校验不生效。</div>
                    </el-form-item>

                    <el-form-item label="飞书 App ID">
                      <el-input
                        v-model="globalSettings.feishuAppId"
                        placeholder="请输入飞书应用 App ID"
                        clearable
                      />
                    </el-form-item>

                    <el-form-item label="飞书 App Secret">
                      <el-input
                        v-model="globalSettings.feishuAppSecret"
                        type="password"
                        show-password
                        placeholder="请输入飞书应用 App Secret"
                        clearable
                      />
                    </el-form-item>

                    <el-form-item label="接收目标类型">
                      <el-select v-model="globalSettings.feishuReceiveIdType" style="width: 100%;">
                        <el-option label="群会话 chat_id" value="chat_id" />
                        <el-option label="用户 open_id" value="open_id" />
                        <el-option label="用户 union_id" value="union_id" />
                        <el-option label="用户 user_id" value="user_id" />
                      </el-select>
                      <div class="section-subtitle">如果是群推送，通常保持 `chat_id` 即可。</div>
                    </el-form-item>

                    <el-form-item :label="globalSettings.feishuReceiveIdType === 'chat_id' ? '群会话 ID' : '接收目标 ID'">
                      <el-input
                        v-model="globalSettings.feishuReceiveId"
                        :placeholder="globalSettings.feishuReceiveIdType === 'chat_id' ? '请输入飞书群会话 ID（chat_id）' : '请输入对应的接收目标 ID'"
                        clearable
                      />
                      <div class="section-subtitle">当分群推送关闭或分群目标未配置完整时，会默认回退到这里统一推送。</div>
                    </el-form-item>
                  </el-form>
                </div>
              </el-collapse-transition>
            </div>

            <div class="settings-subsection">
              <button
                type="button"
                class="settings-subsection-toggle"
                @click="toggleSettingsSection('sellerIdentityNotice')"
              >
                <span class="settings-subsection-title">卖家身份通知</span>
                <el-icon class="settings-section-toggle__icon">
                  <ArrowUp v-if="settingsSectionExpanded.sellerIdentityNotice" />
                  <ArrowDown v-else />
                </el-icon>
              </button>
              <el-collapse-transition>
                <div v-if="settingsSectionExpanded.sellerIdentityNotice" class="settings-subsection-body">
                  <el-form label-position="top">
                    <el-form-item label="启用按卖家身份分群推送">
                      <el-switch
                        v-model="globalSettings.feishuSplitBySellerTypeEnabled"
                        inline-prompt
                        active-text="开启"
                        inactive-text="关闭"
                      />
                      <div class="section-subtitle">开启后，个人卖家和同行商品会分别推送到不同飞书群；关闭时继续统一推送到上面的默认群。</div>
                    </el-form-item>

                    <el-form-item label="个人卖家群 chat_id">
                      <el-input
                        v-model="globalSettings.feishuPersonalSellerChatId"
                        placeholder="请输入个人卖家商品推送群的 chat_id"
                        clearable
                      />
                      <div class="section-subtitle">个人卖家商品卡片会优先推送到这个群。</div>
                    </el-form-item>

                    <el-form-item label="同行群 chat_id">
                      <el-input
                        v-model="globalSettings.feishuColleagueSellerChatId"
                        placeholder="请输入同行商品推送群的 chat_id"
                        clearable
                      />
                      <div class="section-subtitle">同行商品卡片会优先推送到这个群。</div>
                    </el-form-item>

                    <el-form-item label="个人卖家卡片颜色">
                      <el-select v-model="globalSettings.feishuPersonalSellerCardTemplate" style="width: 100%;">
                        <el-option label="橙色 orange（推荐）" value="orange" />
                        <el-option label="红色 red" value="red" />
                        <el-option label="黄色 yellow" value="yellow" />
                        <el-option label="蓝色 blue" value="blue" />
                      </el-select>
                      <div class="section-subtitle">同行卡片后续固定使用更克制的灰色系，个人卖家卡片可用醒目颜色突出提醒。</div>
                    </el-form-item>
                  </el-form>
                </div>
              </el-collapse-transition>
            </div>
          </el-card>

          <el-card class="glass-card" shadow="hover">
            <template #header>
              <span style="font-weight: 600;">配置建议</span>
            </template>
            <el-alert
              title="建议先用“仅推送”观察一段时间，再开启自动锁单。"
              type="info"
              :closable="false"
              show-icon
            />
            <el-space direction="vertical" fill style="width: 100%; margin-top: 14px;">
              <div style="font-size: 13px; line-height: 1.8; color: #64748b;">1. 规则关键词尽量聚焦单一品类，避免跨度过大。</div>
              <div style="font-size: 13px; line-height: 1.8; color: #64748b;">2. 对高风险词使用排除词兜底，降低误命中率。</div>
              <div style="font-size: 13px; line-height: 1.8; color: #64748b;">3. Provider 切换后建议做一次轮询验证模型响应质量。</div>
            </el-space>
          </el-card>
        </el-space>
      </el-col>
    </el-row>

    <div class="settings-sticky-actions" style="margin-top: 16px;">
      <el-card class="glass-card" shadow="hover">
        <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
          <div>
            <div style="font-weight: 600; color: #1f2937;">保存前检查</div>
            <div class="section-subtitle">确认关键词、价格区间、Provider 和 Webhook 配置均已填写正确。</div>
          </div>
          <el-space wrap>
            <el-button @click="resetSettings">
              <el-icon><RefreshLeft /></el-icon>
              重置为已保存配置
            </el-button>
            <el-button type="primary" :loading="saving" @click="saveSettings">
              <el-icon><Check /></el-icon>
              保存配置
            </el-button>
          </el-space>
        </div>
      </el-card>
    </div>

    <el-dialog
      v-model="addRuleDialogVisible"
      title="新增监控规则"
      width="640px"
      destroy-on-close
      @closed="resetNewRuleForm"
    >
      <el-form label-position="top">
        <el-row :gutter="16">
          <el-col :xs="24" :md="12">
            <el-form-item label="监控关键词">
              <el-input v-model="newRuleForm.keyword" placeholder="例如：iPhone 15 Pro" clearable />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="排除词">
              <el-input v-model="newRuleForm.exclude" placeholder="例如：扩容, 碎屏, 伊拉克" clearable />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="最低价">
              <el-input-number v-model="newRuleForm.minPrice" :min="0" :precision="0" controls-position="right" style="width: 100%;" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="最高价">
              <el-input-number v-model="newRuleForm.maxPrice" :min="0" :precision="0" controls-position="right" style="width: 100%;" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="发布时间">
              <el-select v-model="newRuleForm.publishTimeFilter" style="width: 100%;">
                <el-option label="1天内" value="1d" />
                <el-option label="3天内" value="3d" />
                <el-option label="7天内" value="7d" />
                <el-option label="14天内" value="14d" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="锁单策略">
              <el-select v-model="newRuleForm.lockStrategy" style="width: 100%;" @change="handleRuleActionsChange(newRuleForm)">
                <el-option label="关闭锁单" value="off" />
                <el-option label="仅个人卖家锁单" value="personal" />
                <el-option label="仅同行锁单" value="colleague" />
                <el-option label="全部锁单" value="all" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="规则状态">
              <el-switch v-model="newRuleForm.isActive" inline-prompt active-text="启用" inactive-text="停用" />
            </el-form-item>
          </el-col>
          <el-col :xs="24">
            <el-form-item label="自动动作">
              <el-checkbox-group v-model="newRuleForm.actions" @change="handleRuleActionsChange(newRuleForm)">
                <el-space wrap>
                  <el-checkbox label="notify">仅推送</el-checkbox>
                  <el-checkbox label="bargain">AI 自动砍价</el-checkbox>
                </el-space>
              </el-checkbox-group>
              <div class="section-subtitle">创建后会自动插入列表顶部并展开，便于继续补充细节。</div>
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <div style="display: flex; justify-content: flex-end; gap: 12px;">
          <el-button @click="addRuleDialogVisible = false">取消</el-button>
          <el-button type="primary" @click="confirmAddRule">确认新增</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  ArrowDown,
  ArrowUp,
  Check,
  Delete,
  Plus,
  RefreshLeft
} from '@element-plus/icons-vue'
import { configService } from '../utils/api'

const defaultGlobalSettings = {
  interval: 8,
  searchPageCount: 10,
  monitorAutoStopMinutes: 0,
  aiProvider: 'xiaomi',
  zhipuKey: '',
  zhipuModel: 'mimo-v2.5-pro',
  deepseekKey: '',
  webhook: '',
  feishuEnabled: false,
  feishuAppId: '',
  feishuAppSecret: '',
  feishuReceiveIdType: 'chat_id',
  feishuReceiveId: '',
  feishuSplitBySellerTypeEnabled: false,
  feishuPersonalSellerChatId: '',
  feishuColleagueSellerChatId: '',
  feishuPersonalSellerMentionEnabled: false,
  feishuMentionUserIdType: 'open_id',
  feishuMentionUserIds: '',
  feishuPersonalSellerCardTemplate: 'orange',
  feishuCardActionPermissionEnabled: true,
  colleagueSellerNameKeywords: ''
};

const keywordRules = ref([])
const globalSettings = ref({ ...defaultGlobalSettings })
const savedSnapshot = ref(null)
const loading = ref(false)
const saving = ref(false)
const loadError = ref(false)
const expandedRuleKey = ref(null)
const addRuleDialogVisible = ref(false)
const ruleKeySeed = ref(0)
const settingsSectionExpanded = ref({
  globalConfig: true,
  colleagueRecognition: false,
  feishuPush: false,
  sellerIdentityNotice: false
})
const publishTimeLabelMap = {
  '1d': '1天内',
  '3d': '3天内',
  '7d': '7天内',
  '14d': '14天内'
}

const createRuleKey = () => `rule-${Date.now()}-${ruleKeySeed.value++}`

const formatPriceRange = (rule = {}) => {
  const min = rule.minPrice ?? null
  const max = rule.maxPrice ?? null

  if (min === null && max === null) {
    return '价格: 不限'
  }
  if (min !== null && max !== null) {
    return `价格: ${min} - ${max}`
  }
  if (min !== null) {
    return `价格: >= ${min}`
  }
  return `价格: <= ${max}`
}

const formatPublishTime = (value) => `发布: ${publishTimeLabelMap[value] || '3天内'}`

const formatActions = (rule = {}) => {
  const labels = normalizeRuleActions(rule).map((action) => ({
    notify: '仅推送',
    bargain: 'AI 自动砍价',
    lock: '直接锁单'
  }[action] || action))

  return `动作: ${labels.join(' / ')}`
}

const normalizeRuleActions = (rule = {}) => {
  const rawActions = Array.isArray(rule.actions)
    ? rule.actions
    : [
        ...(rule.autoBargain ? ['bargain'] : []),
        ...(!rule.autoBargain && rule.action && rule.action !== 'lock' ? [rule.action] : [])
      ]

  const uniqueActions = [...new Set(rawActions.filter(Boolean))]

  if (uniqueActions.some(action => action !== 'notify' && action !== 'lock')) {
    return uniqueActions.filter(action => action !== 'notify' && action !== 'lock')
  }

  return uniqueActions.length ? uniqueActions.filter(action => action !== 'lock') : ['notify']
}

const normalizeRule = (rule = {}) => {
  const lockStrategy = rule.lockStrategy || (rule.autoLock || (rule.actions && rule.actions.includes('lock')) ? 'all' : 'off')
  return {
    id: rule.id ?? null,
    clientKey: rule.clientKey || createRuleKey(),
    keyword: rule.keyword || '',
    exclude: rule.exclude || '',
    minPrice: rule.minPrice ?? null,
    maxPrice: rule.maxPrice ?? null,
    publishTimeFilter: rule.publishTimeFilter && rule.publishTimeFilter !== 'latest' ? rule.publishTimeFilter : '3d',
    action: rule.action || 'notify',
    actions: normalizeRuleActions(rule),
    autoBargain: rule.autoBargain === true,
    autoLock: lockStrategy !== 'off',
    lockStrategy: lockStrategy,
    isActive: rule.isActive !== false
  }
}

const splitColleagueSellerNameKeywords = (value) => [...new Set(
  String(value || '')
    .split(/[\n,，]+/)
    .map(keyword => keyword.trim())
    .filter(Boolean)
)]

const normalizeColleagueSellerNameKeywords = (value) => splitColleagueSellerNameKeywords(value)

const serializeColleagueSellerNameKeywords = (value) => normalizeColleagueSellerNameKeywords(value).join(', ')

const snapshotState = () => ({
  rules: keywordRules.value.map(rule => ({ ...rule })),
  globalSettings: { ...globalSettings.value }
})

const restoreSnapshot = (snapshot) => {
  keywordRules.value = (snapshot?.rules || []).map(normalizeRule)
  globalSettings.value = {
    ...defaultGlobalSettings,
    ...(snapshot?.globalSettings || {}),
    colleagueSellerNameKeywords: serializeColleagueSellerNameKeywords(
      snapshot?.globalSettings?.colleagueSellerNameKeywords
    )
  }
  expandedRuleKey.value = keywordRules.value[0]?.clientKey ?? null
}

const validateBeforeSave = () => {
  if (!keywordRules.value.length) {
    ElMessage.warning('当前没有监控规则。为避免误清空，请至少保留一条规则后再保存。')
    return false
  }
  const invalidRule = keywordRules.value.find(rule => rule.isActive !== false && !rule.keyword?.trim())
  if (invalidRule) {
    ElMessage.warning('启用状态的规则必须填写监控关键词')
    return false
  }
  if (globalSettings.value.feishuEnabled) {
    if (!globalSettings.value.feishuAppId?.trim()) {
      ElMessage.warning('启用飞书卡片推送时必须填写 App ID')
      return false
    }
    if (!globalSettings.value.feishuAppSecret?.trim()) {
      ElMessage.warning('启用飞书卡片推送时必须填写 App Secret')
      return false
    }
    if (!globalSettings.value.feishuReceiveId?.trim()) {
      ElMessage.warning(globalSettings.value.feishuReceiveIdType === 'chat_id' ? '启用飞书卡片推送时必须填写群会话 ID' : '启用飞书卡片推送时必须填写接收目标 ID')
      return false
    }
    if (globalSettings.value.feishuSplitBySellerTypeEnabled && globalSettings.value.feishuReceiveIdType !== 'chat_id') {
      ElMessage.warning('开启按卖家身份分群推送时，接收目标类型必须为群会话 chat_id')
      return false
    }
    if (globalSettings.value.feishuSplitBySellerTypeEnabled && !globalSettings.value.feishuPersonalSellerChatId?.trim()) {
      ElMessage.warning('开启按卖家身份分群推送后，必须填写个人卖家群 chat_id')
      return false
    }
    if (globalSettings.value.feishuSplitBySellerTypeEnabled && !globalSettings.value.feishuColleagueSellerChatId?.trim()) {
      ElMessage.warning('开启按卖家身份分群推送后，必须填写同行群 chat_id')
      return false
    }
  }
  return true
}

const loadConfig = async () => {
  loading.value = true
  try {
    const config = await configService.getConfig()
    const snapshot = {
      rules: (config?.rules || []).map(normalizeRule),
      globalSettings: { ...defaultGlobalSettings, ...(config?.globalSettings || {}) }
    }

    restoreSnapshot(snapshot)
    savedSnapshot.value = snapshotState()
    loadError.value = false
  } catch (error) {
    console.error('获取配置失败:', error)
    loadError.value = true
    ElMessage.error(error?.response?.data?.detail || error?.message || '获取配置失败，请检查后端服务')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadConfig()
})

const newRuleForm = ref(normalizeRule())

const resetNewRuleForm = () => {
  newRuleForm.value = normalizeRule()
}

const openAddRuleDialog = () => {
  resetNewRuleForm()
  addRuleDialogVisible.value = true
}

const confirmAddRule = () => {
  const nextRule = normalizeRule(newRuleForm.value)
  keywordRules.value.unshift(nextRule)
  expandedRuleKey.value = nextRule.clientKey
  addRuleDialogVisible.value = false
  resetNewRuleForm()
}

const toggleRuleExpanded = (clientKey) => {
  expandedRuleKey.value = expandedRuleKey.value === clientKey ? null : clientKey
}

const toggleSettingsSection = (sectionKey) => {
  const nextExpanded = !settingsSectionExpanded.value[sectionKey]
  settingsSectionExpanded.value = {
    globalConfig: false,
    colleagueRecognition: false,
    feishuPush: false,
    sellerIdentityNotice: false
  }
  settingsSectionExpanded.value[sectionKey] = nextExpanded
}

const removeRule = (index) => {
  const [removedRule] = keywordRules.value.splice(index, 1)
  if (removedRule?.clientKey === expandedRuleKey.value) {
    expandedRuleKey.value = keywordRules.value[0]?.clientKey ?? null
  }
}

const resetSettings = () => {
  restoreSnapshot(savedSnapshot.value)
  ElMessage.success('已恢复为当前已保存配置')
}

const handleRuleActionsChange = (rule) => {
  const nextActions = normalizeRuleActions(rule)
  rule.actions = nextActions
  rule.autoBargain = nextActions.includes('bargain')
  rule.action = nextActions.includes('bargain')
    ? 'bargain'
    : 'notify'
  if (rule.lockStrategy && rule.lockStrategy !== 'off') {
    rule.autoLock = true
  } else {
    rule.autoLock = false
  }
}

const saveSettings = async () => {
  if (!validateBeforeSave()) {
    return
  }

  saving.value = true
  try {
    const colleagueSellerNameKeywords = serializeColleagueSellerNameKeywords(
      globalSettings.value.colleagueSellerNameKeywords
    )
    const payload = {
      rules: keywordRules.value.map(rule => ({
        id: rule.id ?? null,
        keyword: rule.keyword?.trim() || '',
        exclude: rule.exclude || '',
        minPrice: rule.minPrice ?? null,
        maxPrice: rule.maxPrice ?? null,
        publishTimeFilter: rule.publishTimeFilter && rule.publishTimeFilter !== 'latest' ? rule.publishTimeFilter : '3d',
        isActive: rule.isActive !== false,
        actions: normalizeRuleActions(rule),
        autoBargain: normalizeRuleActions(rule).includes('bargain'),
        autoLock: rule.lockStrategy && rule.lockStrategy !== 'off',
        lockStrategy: rule.lockStrategy || 'off',
        action: normalizeRuleActions(rule).includes('bargain')
            ? 'bargain'
            : 'notify'
      })),
      globalSettings: {
          ...globalSettings.value,
          interval: Number(globalSettings.value.interval) || defaultGlobalSettings.interval,
          searchPageCount: Math.max(0, Number(globalSettings.value.searchPageCount) || 0),
          monitorAutoStopMinutes: Math.max(0, Number(globalSettings.value.monitorAutoStopMinutes) || 0),
          feishuAppId: globalSettings.value.feishuAppId?.trim() || '',
          feishuAppSecret: globalSettings.value.feishuAppSecret?.trim() || '',
          feishuReceiveIdType: globalSettings.value.feishuReceiveIdType || defaultGlobalSettings.feishuReceiveIdType,
          feishuReceiveId: globalSettings.value.feishuReceiveId?.trim() || '',
          feishuPersonalSellerChatId: globalSettings.value.feishuPersonalSellerChatId?.trim() || '',
          feishuColleagueSellerChatId: globalSettings.value.feishuColleagueSellerChatId?.trim() || '',
          feishuMentionUserIdType: globalSettings.value.feishuMentionUserIdType || defaultGlobalSettings.feishuMentionUserIdType,
          feishuMentionUserIds: globalSettings.value.feishuMentionUserIds?.trim() || '',
          feishuPersonalSellerCardTemplate: globalSettings.value.feishuPersonalSellerCardTemplate || defaultGlobalSettings.feishuPersonalSellerCardTemplate,
          feishuCardActionPermissionEnabled: globalSettings.value.feishuCardActionPermissionEnabled !== false,
          colleagueSellerNameKeywords
        }
    }

    const res = await configService.saveConfig(payload)
    globalSettings.value.colleagueSellerNameKeywords = colleagueSellerNameKeywords
    savedSnapshot.value = snapshotState()
    ElMessage.success(res?.message || '配置保存成功')
  } catch (error) {
    console.error('保存配置失败:', error)
    const errorDetail = error?.response?.data?.detail || error?.message || '保存配置失败'
    ElMessage.error(errorDetail.includes('自动监控') ? '请停止自动监控后再保存配置' : errorDetail)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.rule-card {
  border: 1px solid #e5e7eb;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}

.rule-card:hover,
.rule-card--expanded {
  border-color: #cfe1ff;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.06);
}

.rule-card-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}

.rule-card-main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
  flex: 1;
}

.rule-card-index {
  background: #ecf5ff;
  color: #409eff;
  font-weight: 700;
  flex-shrink: 0;
}

.rule-card-content {
  min-width: 0;
}

.rule-card-title {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.rule-card-name {
  font-size: 15px;
  font-weight: 600;
  color: #1f2937;
}

.rule-card-subtitle {
  margin-top: 4px;
}

.rule-card-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.rule-card-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10px;
  flex-shrink: 0;
}

.rule-card-icon-actions {
  display: flex;
  gap: 8px;
}

.rule-action-button {
  width: 28px;
  height: 28px;
  padding: 0;
}

.rule-card-body {
  margin-top: 18px;
  padding-top: 18px;
  border-top: 1px solid #eef2f7;
}

.settings-section-toggle,
.settings-subsection-toggle {
  width: 100%;
  border: 0;
  background: transparent;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  text-align: left;
  cursor: pointer;
}

.settings-section-toggle__icon {
  color: #64748b;
  font-size: 18px;
  flex-shrink: 0;
}

.settings-subsection {
  margin-top: 22px;
  padding-top: 18px;
  border-top: 1px solid #eef2f7;
}

.settings-subsection--first {
  margin-top: 0;
  padding-top: 0;
  border-top: 0;
}

.settings-subsection:first-of-type {
  margin-top: 12px;
}

.settings-subsection-title {
  font-size: 15px;
  font-weight: 600;
  color: #1f2937;
}

.settings-subsection-body {
  margin-top: 16px;
}

@media (max-width: 768px) {
  .rule-card-header {
    flex-direction: column;
  }

  .rule-card-actions {
    width: 100%;
    flex-direction: row;
    justify-content: space-between;
    align-items: center;
  }
}
</style>
