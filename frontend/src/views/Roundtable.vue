<template>
  <div class="page rt-page">
    <div class="page-head">
      <div>
        <h2 class="page-title">圆桌论坛</h2>
        <p class="page-desc">配置多位平级智能体，围绕议题相互 @ 点名接力讨论，最终由主持人汇总成项目成果。</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="createNew">新建圆桌</el-button>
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
        <el-form label-position="top">
          <div class="grid">
            <el-form-item label="名称">
              <el-input v-model="form.name" placeholder="如：产品方案评审会" />
            </el-form-item>
            <el-form-item label="启用">
              <el-switch v-model="form.enabled" />
            </el-form-item>
            <el-form-item label="最大接力轮数">
              <el-input-number v-model="form.max_rounds" :min="1" :max="50" />
            </el-form-item>
            <el-form-item label="主持人（汇总）">
              <el-select v-model="form.moderator_member_id" clearable placeholder="留空则不汇总" style="width: 100%">
                <el-option
                  v-for="m in form.members"
                  :key="m._key"
                  :label="m.name || '（未命名）'"
                  :value="m.id"
                  :disabled="!m.id"
                />
              </el-select>
            </el-form-item>
          </div>
          <el-form-item label="描述">
            <el-input v-model="form.description" placeholder="这个圆桌讨论什么、产出什么" />
          </el-form-item>
        </el-form>

        <el-divider content-position="left">
          圆桌成员（{{ form.members.length }}）
          <el-button class="add-sub" size="small" type="primary" plain @click="addMember">添加成员</el-button>
        </el-divider>
        <el-collapse v-if="form.members.length" v-model="openMembers">
          <el-collapse-item v-for="(member, index) in form.members" :key="member._key" :name="member._key">
            <template #title>
              <span class="sub-dot" :style="{ background: member.color || '#6366f1' }"></span>
              <span class="sub-title">{{ member.name || `成员 ${index + 1}` }}</span>
              <el-tag v-if="form.moderator_member_id && member.id === form.moderator_member_id" size="small" type="warning">主持人</el-tag>
              <el-tag v-if="member.is_active === false" size="small" type="info">停用</el-tag>
            </template>
            <MemberForm :member="member" @remove="removeMember(index)" />
          </el-collapse-item>
        </el-collapse>
        <el-empty v-else description="至少添加两位成员才能形成讨论" :image-size="60" />

        <div class="actions">
          <el-button type="primary" :loading="saving" @click="save">保存配置</el-button>
          <el-button
            v-if="form.id"
            type="success"
            :disabled="!form.enabled"
            :loading="entering"
            @click="enterRoundtable"
          >进入圆桌</el-button>
          <el-button v-if="form.id" type="danger" plain @click="remove">删除</el-button>
        </div>
        <p v-if="form.id && !form.enabled" class="hint">需先启用并保存，才能进入圆桌对话。</p>
      </section>

      <section v-else class="rt-editor panel placeholder">
        <el-empty description="选择左侧圆桌进行编辑，或新建一个" />
      </section>
    </div>
  </div>
</template>

<script setup>
import { defineComponent, h, onMounted, reactive, ref } from 'vue'
import {
  ElButton, ElCollapse, ElCollapseItem, ElColorPicker, ElDivider, ElEmpty,
  ElForm, ElFormItem, ElInput, ElInputNumber, ElMessage, ElMessageBox,
  ElOption, ElSelect, ElSwitch, ElTag
} from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import api from '../utils/api'

const router = useRouter()
const PALETTE = ['#ef4444', '#f59e0b', '#10b981', '#3b82f6', '#8b5cf6', '#ec4899', '#14b8a6', '#6366f1']

function blankLlm() {
  return { provider: '', base_url: '', api_key: '', model: '', temperature: null, max_tokens: null, reasoning_effort: '' }
}
function blankMember(index) {
  return {
    _key: `${Date.now()}-${Math.random()}`,
    id: '', name: '', description: '', system_prompt: '', color: PALETTE[index % PALETTE.length],
    llm_config: blankLlm(), sort_order: index, is_active: true
  }
}
function normalizeMember(raw, index) {
  return {
    ...blankMember(index), ...(raw || {}),
    _key: raw?.id || `${Date.now()}-${Math.random()}`,
    llm_config: { ...blankLlm(), ...(raw?.llm_config || {}) }
  }
}

const MemberForm = defineComponent({
  props: { member: { type: Object, required: true } },
  emits: ['remove'],
  setup(props, { emit }) {
    return () => h('div', { class: 'member-form' }, [
      h('div', { class: 'grid' }, [
        h(ElFormItem, { label: '成员名称' }, () => h(ElInput, {
          modelValue: props.member.name,
          'onUpdate:modelValue': (v) => (props.member.name = v),
          placeholder: '如：产品经理、架构师'
        })),
        h(ElFormItem, { label: '发言颜色' }, () => h(ElColorPicker, {
          modelValue: props.member.color,
          'onUpdate:modelValue': (v) => (props.member.color = v)
        })),
        h(ElFormItem, { label: '状态' }, () => h(ElSwitch, {
          modelValue: props.member.is_active !== false,
          'onUpdate:modelValue': (v) => (props.member.is_active = v)
        }))
      ]),
      h(ElFormItem, { label: '角色定位 / 职责' }, () => h(ElInput, {
        modelValue: props.member.description,
        'onUpdate:modelValue': (v) => (props.member.description = v),
        placeholder: '一句话说明 TA 在圆桌上负责什么（其他成员据此决定是否 @ TA）'
      })),
      h(ElFormItem, { label: '系统提示词' }, () => h(ElInput, {
        modelValue: props.member.system_prompt,
        'onUpdate:modelValue': (v) => (props.member.system_prompt = v),
        type: 'textarea', rows: 4,
        placeholder: '定义该成员的专业视角、立场与发言风格'
      })),
      h(ElDivider, { contentPosition: 'left' }, () => '模型覆盖（留空跟随个人 Agent 配置）'),
      h('div', { class: 'grid' }, [
        h(ElFormItem, { label: '服务商' }, () => h(ElInput, {
          modelValue: props.member.llm_config.provider,
          'onUpdate:modelValue': (v) => (props.member.llm_config.provider = v),
          placeholder: 'openai-compatible'
        })),
        h(ElFormItem, { label: '模型' }, () => h(ElInput, {
          modelValue: props.member.llm_config.model,
          'onUpdate:modelValue': (v) => (props.member.llm_config.model = v)
        })),
        h(ElFormItem, { label: 'API 地址' }, () => h(ElInput, {
          modelValue: props.member.llm_config.base_url,
          'onUpdate:modelValue': (v) => (props.member.llm_config.base_url = v)
        })),
        h(ElFormItem, { label: 'API Key' }, () => h(ElInput, {
          modelValue: props.member.llm_config.api_key,
          'onUpdate:modelValue': (v) => (props.member.llm_config.api_key = v),
          type: 'password', showPassword: true
        })),
        h(ElFormItem, { label: '温度' }, () => h(ElInputNumber, {
          modelValue: props.member.llm_config.temperature,
          'onUpdate:modelValue': (v) => (props.member.llm_config.temperature = v),
          min: 0, max: 2, step: 0.1
        })),
        h(ElFormItem, { label: '思考强度' }, () => h(ElSelect, {
          modelValue: props.member.llm_config.reasoning_effort,
          'onUpdate:modelValue': (v) => (props.member.llm_config.reasoning_effort = v),
          clearable: true, style: 'width:100%'
        }, () => ['low', 'medium', 'high'].map((item) => h(ElOption, { label: item, value: item }))))
      ]),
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
const openMembers = ref([])
const roundtables = ref([])
const form = reactive({
  id: '', name: '圆桌论坛', description: '', enabled: false,
  max_rounds: 8, moderator_member_id: '', members: []
})

async function loadList(preferId = '') {
  listLoading.value = true
  try {
    roundtables.value = await api.get('/agent/roundtables')
    const target = roundtables.value.find((item) => item.id === preferId) || roundtables.value[0]
    if (target) apply(target)
  } catch {
    /* ignore */
  } finally {
    listLoading.value = false
  }
}

function apply(data) {
  Object.assign(form, {
    id: data.id || '',
    name: data.name || '圆桌论坛',
    description: data.description || '',
    enabled: Boolean(data.enabled),
    max_rounds: data.max_rounds || 8,
    moderator_member_id: data.moderator_member_id || '',
    members: (data.members || []).map((item, index) => normalizeMember(item, index))
  })
  openMembers.value = form.members.map((item) => item._key)
  editing.value = Boolean(form.id)
}

function createNew() {
  editing.value = true
  Object.assign(form, {
    id: '', name: '新圆桌', description: '', enabled: false,
    max_rounds: 8, moderator_member_id: '', members: [blankMember(0), blankMember(1)]
  })
  openMembers.value = form.members.map((item) => item._key)
}

function select(item) {
  apply(item)
}

function addMember() {
  const member = blankMember(form.members.length)
  form.members.push(member)
  openMembers.value.push(member._key)
}
function removeMember(index) {
  const [gone] = form.members.splice(index, 1)
  if (gone && gone.id === form.moderator_member_id) form.moderator_member_id = ''
}

function payloadMember(member, index) {
  const llm = {}
  Object.entries(member.llm_config || {}).forEach(([key, value]) => {
    if (value !== '' && value !== null && value !== undefined) llm[key] = value
  })
  return {
    id: member.id || undefined,
    name: member.name,
    description: member.description,
    system_prompt: member.system_prompt,
    color: member.color,
    llm_config: llm,
    sort_order: index,
    is_active: member.is_active !== false
  }
}

async function save() {
  if (!form.name.trim()) return ElMessage.error('圆桌名称不能为空')
  if (form.members.length < 2) return ElMessage.error('至少需要两位成员')
  for (const member of form.members) {
    if (!member.name.trim()) return ElMessage.error('成员名称不能为空')
    if (!member.system_prompt.trim()) return ElMessage.error(`成员「${member.name}」的提示词不能为空`)
  }
  saving.value = true
  try {
    const data = await api.post('/agent/roundtable', {
      id: form.id || undefined,
      name: form.name,
      description: form.description,
      enabled: form.enabled,
      max_rounds: form.max_rounds,
      moderator_member_id: form.moderator_member_id || null,
      members: form.members.map(payloadMember)
    })
    apply(data)
    await loadList(data.id)
    apply(data)
    ElMessage.success('已保存')
  } catch {
    /* ignore */
  } finally {
    saving.value = false
  }
}

async function enterRoundtable() {
  entering.value = true
  try {
    const conv = await api.post('/agent/roundtable/conversation', { roundtable_id: form.id })
    router.push({ path: '/chat', query: { conversation: conv.id, origin: 'roundtable' } })
  } catch {
    /* ignore */
  } finally {
    entering.value = false
  }
}

async function remove() {
  try {
    await ElMessageBox.confirm('删除圆桌配置？已产生的讨论会话会保留。', '删除确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    await api.delete('/agent/roundtable', { params: { roundtable_id: form.id } })
    Object.assign(form, { id: '', name: '圆桌论坛', description: '', enabled: false, max_rounds: 8, moderator_member_id: '', members: [] })
    editing.value = false
    await loadList()
    ElMessage.success('已删除')
  } catch {
    /* ignore */
  }
}

onMounted(() => loadList())
</script>

<style scoped>
.rt-page { padding-bottom: 24px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin-bottom: 14px; }
.rt-body { display: flex; gap: 14px; align-items: flex-start; flex-wrap: wrap; }
.rt-list { width: 240px; flex: none; }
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
.member-actions { margin-top: 4px; }
.sub-title { margin-right: 10px; font-weight: 600; }
.sub-dot { width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; display: inline-block; }
.add-sub { margin-left: 10px; }
.actions { display: flex; gap: 10px; margin-top: 18px; }
.hint { margin-top: 10px; font-size: 12px; color: var(--app-muted); }
</style>
