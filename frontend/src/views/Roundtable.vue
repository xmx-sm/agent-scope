<template>
  <div class="page rt-page">
    <div class="page-head">
      <div>
        <h2 class="page-title">圆桌论坛</h2>
        <p class="page-desc">多位平级智能体围绕议题协作：可自动 @ 点名，或按你设定的顺序接力；每位成员可独立配置模型与工具，最后由主持人汇总成果。</p>
      </div>
      <div class="head-actions">
        <el-button :icon="Collection" @click="presetDrawer = true">模型预设（{{ presets.length }}）</el-button>
        <el-button type="primary" :icon="Plus" @click="createNew">新建圆桌</el-button>
      </div>
    </div>

    <div class="rt-body">
      <aside class="rt-list panel">
        <div v-loading="listLoading" class="rt-list-inner">
          <div
            v-for="item in roundtables"
            :key="item.id"
            class="rt-item"
            :class="{ active: item.id === form.id }"
            @click="select(item)"
          >
            <div class="rt-item-name">{{ item.name }}</div>
            <div class="rt-item-meta">
              <el-tag v-if="item.enabled" size="small" type="success" effect="plain">启用</el-tag>
              <el-tag v-else size="small" type="info" effect="plain">停用</el-tag>
              <span class="rt-count">{{ (item.members || []).length }} 位成员</span>
            </div>
          </div>
          <el-empty v-if="!roundtables.length && !listLoading" description="还没有圆桌，点右上角新建" :image-size="60" />
        </div>
      </aside>

      <section v-if="form.id || editing" class="rt-editor panel" v-loading="loading">
        <div class="right-seg">
          <el-radio-group v-model="rightTab" @change="switchRight">
            <el-radio-button value="config">配置</el-radio-button>
            <el-radio-button value="sessions">会话状态</el-radio-button>
          </el-radio-group>
        </div>
        <div v-show="rightTab === 'config'">
        <el-form label-position="top">
          <div class="grid">
            <el-form-item label="名称">
              <el-input v-model="form.name" placeholder="如：产品方案评审会" />
            </el-form-item>
            <el-form-item label="启用">
              <el-switch v-model="form.enabled" />
            </el-form-item>
            <el-form-item label="接力方式">
              <el-select v-model="form.relay" style="width: 100%">
                <el-option label="自动 @ 点名" value="mention" />
                <el-option label="按顺序接力" value="order" />
              </el-select>
            </el-form-item>
            <el-form-item label="自动开始（主持人发起）">
              <el-switch v-model="form.auto_start" />
            </el-form-item>
            <el-form-item label="轮数上限">
              <div class="row-inline">
                <el-switch v-model="unlimited" active-text="无限" />
                <el-input-number v-if="!unlimited" v-model="form.max_rounds" :min="1" :max="200" />
              </div>
            </el-form-item>
            <el-form-item label="主持人（汇总）">
              <el-select v-model="form.moderator_member_id" clearable placeholder="留空则不汇总" style="width: 100%">
                <el-option v-for="m in form.members" :key="m._key" :label="m.name || '（未命名）'" :value="m.id" :disabled="!m.id" />
              </el-select>
            </el-form-item>
            <el-form-item label="单独工作区">
              <el-switch v-model="form.workspace_enabled" />
            </el-form-item>
          </div>
          <el-form-item label="描述">
            <el-input v-model="form.description" placeholder="这个圆桌讨论什么、产出什么" />
          </el-form-item>
          <el-alert
            v-if="form.workspace_enabled"
            :closable="false"
            type="info"
            :title="form.workspace_path ? '工作区：' + form.workspace_path : '保存后将在 user 目录下按圆桌名创建工作区'"
          />
        </el-form>

        <el-divider content-position="left">
          圆桌成员（{{ form.members.length }}）
          <el-button class="add-sub" size="small" type="primary" plain @click="addMember">添加成员</el-button>
        </el-divider>
        <p v-if="form.relay === 'order'" class="hint">顺序接力：按下方从上到下的顺序轮转发言，可用 ↑/↓ 调整。</p>
        <el-collapse v-if="form.members.length" v-model="openMembers">
          <el-collapse-item v-for="(member, index) in form.members" :key="member._key" :name="member._key">
            <template #title>
              <span class="sub-dot" :style="{ background: member.color || '#6366f1' }"></span>
              <span class="sub-title">{{ index + 1 }}. {{ member.name || '成员' }}</span>
              <el-tag v-if="form.moderator_member_id && member.id === form.moderator_member_id" size="small" type="warning">主持人</el-tag>
              <el-tag v-if="member.tools_enabled" size="small" effect="plain">工具</el-tag>
              <el-tag v-if="member.is_active === false" size="small" type="info">停用</el-tag>
            </template>
            <MemberForm
              :member="member"
              :providers="providers"
              :presets="presets"
              :tool-view="toolView"
              :can-up="index > 0"
              :can-down="index < form.members.length - 1"
              @remove="removeMember(index)"
              @move="dir => moveMember(index, dir)"
              @fetch-models="() => fetchModels(member)"
              @save-preset="() => saveAsPreset(member)"
              @test="() => testMemberModel(member)"
            />
          </el-collapse-item>
        </el-collapse>
        <el-empty v-else description="至少添加两位成员" :image-size="60" />

        <div class="actions">
          <el-button type="primary" :loading="saving" @click="save">保存配置</el-button>
          <el-button v-if="form.id" type="success" :disabled="!form.enabled" :loading="entering" @click="enterRoundtable">进入圆桌</el-button>
          <el-button v-if="form.id" type="danger" plain @click="remove">删除</el-button>
        </div>
        <p v-if="form.id && !form.enabled" class="hint">需先启用并保存，才能进入圆桌对话。</p>
        </div>

        <div v-show="rightTab === 'sessions'" v-loading="sessionsLoading" class="sessions-panel">
          <div class="sessions-head">
            <span class="hint">该圆桌的历史会话与接力进度</span>
            <el-button size="small" @click="loadSessions">刷新</el-button>
          </div>
          <el-table :data="sessions" size="small" stripe>
            <el-table-column prop="title" label="会话" min-width="160" show-overflow-tooltip />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="phaseType(row.phase)" effect="plain">{{ phaseLabel(row.phase) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="轮数" width="80">
              <template #default="{ row }">{{ row.rounds_used }}</template>
            </el-table-column>
            <el-table-column label="发言" width="80">
              <template #default="{ row }">{{ row.speaker_turns }}</template>
            </el-table-column>
            <el-table-column label="更新" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="80">
              <template #default="{ row }">
                <el-button link type="primary" @click="openSession(row)">打开</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!sessions.length && !sessionsLoading" description="暂无会话记录" :image-size="60" />
        </div>
      </section>

      <section v-else class="rt-editor panel placeholder">
        <el-empty description="选择左侧圆桌进行编辑，或新建一个" />
      </section>
    </div>

    <el-drawer v-model="presetDrawer" title="可复用模型预设" size="360px">
      <div class="preset-list">
        <div v-for="p in presets" :key="p.id" class="preset-item">
          <div class="preset-main">
            <div class="preset-name">{{ p.name }}</div>
            <div class="preset-sub">{{ p.provider }} · {{ p.model }}</div>
          </div>
          <el-button link type="danger" size="small" @click="deletePreset(p)">删除</el-button>
        </div>
        <el-empty v-if="!presets.length" description="暂无预设，可在成员卡片里“存为预设”" :image-size="60" />
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { defineComponent, h, onMounted, reactive, ref } from 'vue'
import {
  ElAlert, ElButton, ElCheckbox, ElCollapse, ElCollapseItem, ElColorPicker, ElDivider,
  ElDrawer, ElEmpty, ElForm, ElFormItem, ElInput, ElInputNumber, ElMessage, ElMessageBox,
  ElOption, ElRadio, ElRadioGroup, ElSelect, ElSwitch, ElTable, ElTableColumn, ElTag
} from 'element-plus'
import { Collection, Plus } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import api from '../utils/api'

const router = useRouter()
const PALETTE = ['#ef4444', '#f59e0b', '#10b981', '#3b82f6', '#8b5cf6', '#ec4899', '#14b8a6', '#6366f1']

function blankLlm() {
  return { provider: 'openai-compatible', base_url: '', api_key: '', model: '', temperature: null, max_tokens: null, reasoning_effort: '' }
}
function blankMember(index) {
  return {
    _key: `${Date.now()}-${Math.random()}`,
    id: '', name: '', description: '', system_prompt: '', color: PALETTE[index % PALETTE.length],
    llm_config: blankLlm(), model_source: 'own', preset_id: '',
    tools_enabled: false, allowed_tools: [], sort_order: index, is_active: true, _models: [], _fetching: false,
    _testing: false, _test: null
  }
}
function normalizeMember(raw, index) {
  return {
    ...blankMember(index), ...(raw || {}),
    _key: raw?.id || `${Date.now()}-${Math.random()}`,
    llm_config: { ...blankLlm(), ...(raw?.llm_config || {}) },
    allowed_tools: Array.isArray(raw?.allowed_tools) ? raw.allowed_tools : [],
    _models: [], _fetching: false, _testing: false, _test: null
  }
}

const MemberForm = defineComponent({
  props: {
    member: { type: Object, required: true },
    providers: { type: Array, default: () => [] },
    presets: { type: Array, default: () => [] },
    toolView: { type: Object, default: () => ({ groups: [] }) },
    canUp: Boolean, canDown: Boolean
  },
  emits: ['remove', 'move', 'fetchModels', 'savePreset', 'test'],
  setup(props, { emit }) {
    const m = props.member
    const showModel = () => m.model_source === 'custom'
    const toolGroups = () => (props.toolView.groups || []).filter((g) => (g.tools || []).some((t) => t.enabled))
    const groupChecked = (g) => g.tools.filter((t) => t.enabled).length > 0 &&
      g.tools.filter((t) => t.enabled).every((t) => m.allowed_tools.includes(`${g.name}:${t.name}`))
    const toggleGroup = (g, val) => {
      const names = g.tools.filter((t) => t.enabled).map((t) => `${g.name}:${t.name}`)
      const set = new Set(m.allowed_tools)
      names.forEach((n) => (val ? set.add(n) : set.delete(n)))
      m.allowed_tools = [...set]
    }
    const toggleTool = (key, val) => {
      const set = new Set(m.allowed_tools)
      if (val) set.add(key); else set.delete(key)
      m.allowed_tools = [...set]
    }
    const onProvider = (val) => {
      const p = props.providers.find((x) => x.value === val)
      if (p && p.base_url && !m.llm_config.base_url) m.llm_config.base_url = p.base_url
    }
    const modelOptions = () => (m._models && m._models.length ? m._models : (m.llm_config.model ? [m.llm_config.model] : []))

    return () => h('div', { class: 'member-form' }, [
      h('div', { class: 'grid' }, [
        h(ElFormItem, { label: '成员名称' }, () => h(ElInput, {
          modelValue: m.name, 'onUpdate:modelValue': (v) => (m.name = v), placeholder: '如：产品经理、架构师'
        })),
        h(ElFormItem, { label: '发言颜色' }, () => h(ElColorPicker, {
          modelValue: m.color, 'onUpdate:modelValue': (v) => (m.color = v)
        })),
        h(ElFormItem, { label: '状态' }, () => h(ElSwitch, {
          modelValue: m.is_active !== false, 'onUpdate:modelValue': (v) => (m.is_active = v)
        }))
      ]),
      h('div', { class: 'order-actions' }, [
        h(ElButton, { size: 'small', text: true, disabled: !props.canUp, onClick: () => emit('move', -1) }, () => '↑ 上移'),
        h(ElButton, { size: 'small', text: true, disabled: !props.canDown, onClick: () => emit('move', 1) }, () => '↓ 下移')
      ]),
      h(ElFormItem, { label: '角色定位 / 职责' }, () => h(ElInput, {
        modelValue: m.description, 'onUpdate:modelValue': (v) => (m.description = v),
        placeholder: '一句话说明 TA 负责什么（其他成员据此决定是否 @ TA）'
      })),
      h(ElFormItem, { label: '系统提示词' }, () => h(ElInput, {
        modelValue: m.system_prompt, 'onUpdate:modelValue': (v) => (m.system_prompt = v),
        type: 'textarea', rows: 3, placeholder: '定义该成员的专业视角、立场与发言风格'
      })),

      h(ElDivider, { contentPosition: 'left' }, () => '模型'),
      h(ElFormItem, {}, () => h(ElRadioGroup, {
        modelValue: m.model_source, 'onUpdate:modelValue': (v) => (m.model_source = v)
      }, () => [
        h(ElRadio, { value: 'own' }, () => '跟随个人配置'),
        h(ElRadio, { value: 'system' }, () => '系统默认'),
        h(ElRadio, { value: 'preset' }, () => '选择预设'),
        h(ElRadio, { value: 'custom' }, () => '自定义')
      ])),
      h('div', { class: 'row-inline test-line' }, [
        h(ElButton, {
          size: 'small', type: 'success', plain: true, loading: m._testing,
          onClick: () => emit('test')
        }, () => '测试该模型'),
        m._test
          ? h('span', { class: m._test.ok ? 'test-ok' : 'test-err' },
              m._test.ok ? `✓ ${m._test.elapsed_ms}ms：${m._test.reply}` : `✕ ${m._test.error}`)
          : null
      ]),
      m.model_source === 'preset'
        ? h(ElFormItem, { label: '预设' }, () => h(ElSelect, {
            modelValue: m.preset_id, 'onUpdate:modelValue': (v) => (m.preset_id = v),
            placeholder: '选择一个模型预设', style: 'width:100%'
          }, () => props.presets.map((p) => h(ElOption, { label: `${p.name}（${p.model}）`, value: p.id }))))
        : null,
      showModel()
        ? h('div', { class: 'grid' }, [
            h(ElFormItem, { label: '供应商' }, () => h(ElSelect, {
              modelValue: m.llm_config.provider, 'onUpdate:modelValue': (v) => { m.llm_config.provider = v; onProvider(v) },
              style: 'width:100%'
            }, () => props.providers.map((p) => h(ElOption, { label: p.label, value: p.value })))),
            h(ElFormItem, { label: 'API 地址' }, () => h(ElInput, {
              modelValue: m.llm_config.base_url, 'onUpdate:modelValue': (v) => (m.llm_config.base_url = v)
            })),
            h(ElFormItem, { label: 'API Key' }, () => h(ElInput, {
              modelValue: m.llm_config.api_key, 'onUpdate:modelValue': (v) => (m.llm_config.api_key = v),
              type: 'password', showPassword: true
            })),
            h(ElFormItem, { label: '模型' }, () => h(ElSelect, {
              modelValue: m.llm_config.model, 'onUpdate:modelValue': (v) => (m.llm_config.model = v),
              filterable: true, allowCreate: true, loading: m._fetching, placeholder: '选择或输入模型', style: 'width:100%'
            }, () => modelOptions().map((name) => h(ElOption, { label: name, value: name })))),
            h(ElFormItem, { label: '温度' }, () => h(ElInputNumber, {
              modelValue: m.llm_config.temperature, 'onUpdate:modelValue': (v) => (m.llm_config.temperature = v),
              min: 0, max: 2, step: 0.1
            })),
            h(ElFormItem, { label: '思考强度' }, () => h(ElSelect, {
              modelValue: m.llm_config.reasoning_effort, 'onUpdate:modelValue': (v) => (m.llm_config.reasoning_effort = v),
              clearable: true, style: 'width:100%'
            }, () => ['low', 'medium', 'high'].map((x) => h(ElOption, { label: x, value: x })))),
            h('div', { class: 'row-inline' }, [
              h(ElButton, { size: 'small', loading: m._fetching, onClick: () => emit('fetchModels') }, () => '获取模型列表'),
              h(ElButton, { size: 'small', plain: true, onClick: () => emit('savePreset') }, () => '存为预设')
            ])
          ])
        : null,

      h(ElDivider, { contentPosition: 'left' }, () => '工具'),
      h(ElFormItem, {}, () => h('div', { class: 'row-inline' }, [
        h(ElSwitch, { modelValue: m.tools_enabled, 'onUpdate:modelValue': (v) => (m.tools_enabled = v) }),
        h('span', { class: 'hint' }, '开启后按你的有效工具权限逐项勾选（越权项不可选）')
      ])),
      m.tools_enabled
        ? h('div', { class: 'tool-tree' }, toolGroups().map((g) => h('div', { class: 'tool-group' }, [
            h(ElCheckbox, {
              modelValue: groupChecked(g), indeterminate: m.allowed_tools.some((x) => x.startsWith(`${g.name}:`)) && !groupChecked(g),
              'onUpdate:modelValue': (v) => toggleGroup(g, v), label: g.label
            }),
            h('div', { class: 'tool-items' }, (g.tools || []).map((t) => h(ElCheckbox, {
              key: t.name, disabled: !t.enabled,
              modelValue: m.allowed_tools.includes(`${g.name}:${t.name}`),
              'onUpdate:modelValue': (v) => toggleTool(`${g.name}:${t.name}`, v), label: t.label
            })))
          ])))
        : null,

      h('div', { class: 'member-actions' }, [
        h(ElButton, { type: 'danger', plain: true, size: 'small', onClick: () => emit('remove') }, () => '移除该成员')
      ])
    ])
  }
})

const listLoading = ref(false)
const loading = ref(false)
const saving = ref(false)
const entering = ref(false)
const editing = ref(false)
const unlimited = ref(false)
const openMembers = ref([])
const roundtables = ref([])
const providers = ref([])
const presets = ref([])
const toolView = ref({ groups: [] })
const presetDrawer = ref(false)
const form = reactive({
  id: '', name: '圆桌论坛', description: '', enabled: false,
  max_rounds: 8, relay: 'mention', auto_start: false, moderator_member_id: '',
  workspace_enabled: false, workspace_path: '', members: []
})
const rightTab = ref('config')
const sessions = ref([])
const sessionsLoading = ref(false)

async function loadAux() {
  try { providers.value = await api.get('/agent/providers') } catch { /* ignore */ }
  try { presets.value = await api.get('/agent/model-presets') } catch { /* ignore */ }
  try { toolView.value = await api.get('/tools/mine') } catch { /* ignore */ }
}

async function loadList(preferId = '') {
  listLoading.value = true
  try {
    roundtables.value = await api.get('/agent/roundtables')
    const target = roundtables.value.find((item) => item.id === preferId) || roundtables.value[0]
    if (target) apply(target)
  } catch { /* ignore */ } finally { listLoading.value = false }
}

function apply(data) {
  Object.assign(form, {
    id: data.id || '', name: data.name || '圆桌论坛', description: data.description || '',
    enabled: Boolean(data.enabled), max_rounds: data.max_rounds || 8,
    relay: data.relay || 'mention', auto_start: Boolean(data.auto_start),
    moderator_member_id: data.moderator_member_id || '',
    workspace_enabled: Boolean(data.workspace_enabled), workspace_path: data.workspace_path || '',
    members: (data.members || []).map((item, index) => normalizeMember(item, index))
  })
  unlimited.value = Number(data.max_rounds) === 0
  openMembers.value = form.members.map((item) => item._key)
  editing.value = Boolean(form.id)
  rightTab.value = 'config'
}

function createNew() {
  editing.value = true
  Object.assign(form, {
    id: '', name: '新圆桌', description: '', enabled: false, max_rounds: 8,
    relay: 'mention', auto_start: false, moderator_member_id: '', workspace_enabled: false, workspace_path: '',
    members: [blankMember(0), blankMember(1)]
  })
  unlimited.value = false
  rightTab.value = 'config'
  openMembers.value = form.members.map((item) => item._key)
}

function select(item) { apply(item) }

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}
const PHASE_LABELS = { idle: '未开始', discuss: '讨论中', summarizing: '汇总中', done: '已结束' }
const PHASE_TYPES = { idle: 'info', discuss: 'primary', summarizing: 'warning', done: 'success' }
function phaseLabel(phase) { return PHASE_LABELS[phase] || phase || '未开始' }
function phaseType(phase) { return PHASE_TYPES[phase] || 'info' }

function addMember() {
  const member = blankMember(form.members.length)
  form.members.push(member)
  openMembers.value.push(member._key)
}
function removeMember(index) {
  const [gone] = form.members.splice(index, 1)
  if (gone && gone.id === form.moderator_member_id) form.moderator_member_id = ''
  renumber()
}
function moveMember(index, dir) {
  const target = index + dir
  if (target < 0 || target >= form.members.length) return
  const arr = form.members
  ;[arr[index], arr[target]] = [arr[target], arr[index]]
  renumber()
}
function renumber() { form.members.forEach((member, index) => (member.sort_order = index)) }

function payloadMember(member, index) {
  const llm = {}
  Object.entries(member.llm_config || {}).forEach(([key, value]) => {
    if (value !== '' && value !== null && value !== undefined) llm[key] = value
  })
  return {
    id: member.id || undefined,
    name: member.name, description: member.description, system_prompt: member.system_prompt,
    color: member.color, model_source: member.model_source,
    preset_id: member.model_source === 'preset' ? (member.preset_id || null) : null,
    llm_config: member.model_source === 'custom' ? llm : {},
    tools_enabled: Boolean(member.tools_enabled),
    allowed_tools: member.tools_enabled ? (member.allowed_tools || []) : [],
    sort_order: index, is_active: member.is_active !== false
  }
}

async function fetchModels(member) {
  member._fetching = true
  try {
    const data = await api.post('/agent/models', {
      provider: member.llm_config.provider, base_url: member.llm_config.base_url, api_key: member.llm_config.api_key
    })
    member._models = data.models || []
    ElMessage.success(`获取到 ${member._models.length} 个模型`)
  } catch { /* ignore */ } finally { member._fetching = false }
}

async function testMemberModel(member) {
  if (member.model_source === 'custom' && (!member.llm_config.model || !member.llm_config.base_url)) {
    return ElMessage.warning('请先填写模型与 API 地址')
  }
  if (member.model_source === 'preset' && !member.preset_id) {
    return ElMessage.warning('请先选择模型预设')
  }
  member._testing = true
  member._test = null
  try {
    const payload = { model_source: member.model_source, preset_id: member.preset_id || '' }
    if (member.model_source === 'custom') {
      Object.assign(payload, member.llm_config)
    }
    const data = await api.post('/agent/models/test', payload)
    member._test = { ok: true, reply: data.reply, elapsed_ms: data.elapsed_ms }
  } catch (error) {
    member._test = { ok: false, error: error.message || '测试失败' }
  } finally { member._testing = false }
}

async function saveAsPreset(member) {
  if (!member.llm_config.model || !member.llm_config.base_url) {
    return ElMessage.warning('请先填写模型与 API 地址')
  }
  let name = ''
  try {
    const r = await ElMessageBox.prompt('给这个模型预设起个名字', '存为预设', { inputValidator: (v) => Boolean(v && v.trim()) || '名称不能为空' })
    name = (r.value || '').trim()
  } catch { return }
  try {
    await api.post('/agent/model-preset', {
      name, provider: member.llm_config.provider, base_url: member.llm_config.base_url,
      api_key: member.llm_config.api_key, model: member.llm_config.model,
      temperature: member.llm_config.temperature ?? 0.7, reasoning_effort: member.llm_config.reasoning_effort || 'medium'
    })
    presets.value = await api.get('/agent/model-presets')
    ElMessage.success('已存为预设')
  } catch { /* ignore */ }
}

async function deletePreset(p) {
  try {
    await ElMessageBox.confirm(`删除模型预设「${p.name}」？引用它的成员会回退到个人配置。`, '删除确认', { type: 'warning' })
  } catch { return }
  try {
    await api.delete('/agent/model-preset', { params: { preset_id: p.id } })
    presets.value = await api.get('/agent/model-presets')
    form.members.forEach((mm) => { if (mm.preset_id === p.id) mm.preset_id = '' })
    ElMessage.success('已删除')
  } catch { /* ignore */ }
}

async function save() {
  if (!form.name.trim()) return ElMessage.error('圆桌名称不能为空')
  if (form.members.length < 2) return ElMessage.error('至少需要两位成员')
  for (const member of form.members) {
    if (!member.name.trim()) return ElMessage.error('成员名称不能为空')
    if (!member.system_prompt.trim()) return ElMessage.error(`成员「${member.name}」提示词不能为空`)
    if (member.model_source === 'preset' && !member.preset_id) return ElMessage.error(`成员「${member.name}」请选择模型预设`)
  }
  saving.value = true
  try {
    const data = await api.post('/agent/roundtable', {
      id: form.id || undefined, name: form.name, description: form.description,
      enabled: form.enabled, max_rounds: unlimited.value ? 0 : form.max_rounds,
      relay: form.relay, auto_start: form.auto_start,
      moderator_member_id: form.moderator_member_id || null,
      workspace_enabled: form.workspace_enabled,
      members: form.members.map(payloadMember)
    })
    apply(data)
    await loadList(data.id)
    apply(data)
    ElMessage.success('已保存')
  } catch { /* ignore */ } finally { saving.value = false }
}

async function loadSessions() {
  if (!form.id) { sessions.value = []; return }
  sessionsLoading.value = true
  try { sessions.value = await api.get('/agent/roundtable/sessions', { params: { roundtable_id: form.id } }) }
  catch { sessions.value = [] } finally { sessionsLoading.value = false }
}

function openSession(row) {
  router.push({ path: '/chat', query: { conversation: row.id, origin: 'roundtable' } })
}

function switchRight(tab) {
  rightTab.value = tab
  if (tab === 'sessions') loadSessions()
}

async function enterRoundtable() {
  entering.value = true
  try {
    const conv = await api.post('/agent/roundtable/conversation', { roundtable_id: form.id })
    router.push({
      path: '/chat',
      query: { conversation: conv.id, origin: 'roundtable', ...(form.auto_start ? { autostart: '1' } : {}) }
    })
  } catch { /* ignore */ } finally { entering.value = false }
}

async function remove() {
  const ws = form.workspace_enabled && form.workspace_path ? `\n将同时删除该圆桌的工作区文件夹：\n${form.workspace_path}` : ''
  try {
    await ElMessageBox.confirm(`删除圆桌配置？${ws || '已产生的讨论会话会保留。'}`, '删除确认', { type: 'warning' })
  } catch { return }
  try {
    await api.delete('/agent/roundtable', { params: { roundtable_id: form.id } })
    Object.assign(form, { id: '', name: '圆桌论坛', description: '', enabled: false, max_rounds: 8, relay: 'mention', moderator_member_id: '', workspace_enabled: false, workspace_path: '', members: [] })
    editing.value = false
    await loadList()
    ElMessage.success('已删除')
  } catch { /* ignore */ }
}

onMounted(async () => { await loadAux(); await loadList() })
</script>

<style scoped>
.rt-page { padding-bottom: 24px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin-bottom: 14px; }
.head-actions { display: flex; gap: 10px; }
.rt-body { display: flex; gap: 14px; align-items: flex-start; flex-wrap: wrap; }
.rt-list { width: 220px; flex: none; }
.rt-list-inner { max-height: 70vh; overflow-y: auto; }
.rt-item { padding: 10px 12px; border-radius: 10px; cursor: pointer; margin-bottom: 6px; border: 1px solid transparent; }
.rt-item:hover { background: #f3f4f6; }
.rt-item.active { background: #eff6ff; border-color: var(--app-border); }
.rt-item-name { font-weight: 600; font-size: 14px; margin-bottom: 4px; }
.rt-item-meta { display: flex; align-items: center; gap: 8px; }
.rt-count { font-size: 12px; color: var(--app-muted); }
.rt-editor { flex: 1; min-width: 320px; }
.placeholder { display: flex; align-items: center; justify-content: center; min-height: 240px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0 18px; }
.member-form { padding: 2px 0 8px; }
.member-actions { margin-top: 8px; }
.sub-title { margin-right: 10px; font-weight: 600; }
.sub-dot { width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; display: inline-block; }
.add-sub { margin-left: 10px; }
.actions { display: flex; gap: 10px; margin-top: 18px; }
.hint { font-size: 12px; color: var(--app-muted); margin: 4px 0; }
.row-inline { display: flex; align-items: center; gap: 10px; }
.test-line { margin: 6px 0; }
.test-ok { font-size: 12px; color: #16a34a; }
.test-err { font-size: 12px; color: #dc2626; }
.order-actions { margin: -6px 0 8px; }
.tool-tree { display: flex; flex-direction: column; gap: 8px; }
.tool-group { border: 1px solid var(--app-border); border-radius: 8px; padding: 8px 12px; }
.tool-items { display: flex; flex-wrap: wrap; gap: 16px; margin-top: 6px; padding-left: 8px; }
.preset-list { display: flex; flex-direction: column; gap: 8px; }
.right-seg { margin-bottom: 16px; }
.sessions-panel { min-height: 160px; }
.sessions-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.preset-item { display: flex; align-items: center; justify-content: space-between; padding: 8px 10px; border: 1px solid var(--app-border); border-radius: 8px; }
.preset-name { font-weight: 600; font-size: 14px; }
.preset-sub { font-size: 12px; color: var(--app-muted); }
</style>
