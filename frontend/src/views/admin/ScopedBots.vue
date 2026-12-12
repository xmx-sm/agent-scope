<template>
  <div class="page">
    <h2 class="page-title">公司 / 部门机器人</h2>
    <p class="page-desc">公司管理员管理本公司/部门机器人；平台超管创建时需选择所属公司。消息按发送者本人权限执行（须绑定平台用户且为成员）。长连接进程由平台超管启停。</p>

    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新建机器人</el-button>
      <el-button @click="load">刷新</el-button>
    </div>

    <el-table :data="bots" v-loading="loading" border stripe>
      <el-table-column prop="name" label="名称" min-width="140" />
      <el-table-column v-if="auth.isSuperAdmin" prop="tenant_name" label="公司" min-width="140" />
      <el-table-column prop="platform" label="平台" width="100" />
      <el-table-column label="范围" width="100">
        <template #default="{ row }">{{ row.scope_type === 'tenant' ? '公司' : '部门' }}</template>
      </el-table-column>
      <el-table-column label="接入" width="100">
        <template #default="{ row }">{{ row.mode === 'stream' ? '长连接' : '回调' }}</template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }"><el-tag :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag></template>
      </el-table-column>
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="openIdentity(row)">身份绑定</el-button>
          <el-button size="small" @click="toggle(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
          <el-button size="small" type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="createVisible" title="新建公司/部门机器人" width="460px">
      <el-form label-width="90px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item v-if="auth.isSuperAdmin" label="公司" required>
          <el-select v-model="form.tenant_id" style="width: 100%" placeholder="请选择公司" @change="onTenantChange">
            <el-option
              v-for="t in tenants"
              :key="t.id"
              :label="t.name"
              :value="t.id"
              :disabled="!t.is_active"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="平台">
          <el-select v-model="form.platform" style="width: 100%">
            <el-option label="通用 Webhook" value="webhook" />
            <el-option label="钉钉" value="dingtalk" />
            <el-option label="企业微信" value="wecom" />
            <el-option label="QQ" value="qq" />
          </el-select>
        </el-form-item>
        <el-form-item label="范围">
          <el-select v-model="form.scope_type" style="width: 100%">
            <el-option label="公司" value="tenant" />
            <el-option label="部门" value="department" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.scope_type === 'department'" label="部门">
          <el-select v-model="form.scope_id" style="width: 100%" placeholder="请选择部门">
            <el-option v-for="d in departments" :key="d.id" :label="d.name" :value="d.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="接入方式">
          <el-select v-model="form.mode" style="width: 100%">
            <el-option label="回调（共享端点）" value="callback" />
            <el-option label="长连接（独立进程）" value="stream" />
          </el-select>
        </el-form-item>
        <el-form-item label="允许工具"><el-switch v-model="form.tools_enabled" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="create">创建</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="identityVisible" :title="`身份绑定 · ${currentBot?.name || ''}`" size="520px">
      <el-alert type="info" :closable="false" title="把 IM 发送者标识绑定到平台用户；该用户须为本公司/部门成员，消息以其本人权限执行。" style="margin-bottom: 12px" />
      <div class="toolbar">
        <el-input v-model="bindForm.im_sender_id" placeholder="IM 发送者标识" style="width: 180px" />
        <el-select v-model="bindForm.user_id" filterable placeholder="选择成员" style="width: 160px">
          <el-option v-for="m in members" :key="m.id" :label="`${m.nickname || m.username}（${m.username}）`" :value="m.id" />
        </el-select>
        <el-button type="primary" :disabled="!bindForm.im_sender_id || !bindForm.user_id" @click="bind">绑定</el-button>
      </div>
      <el-table :data="identities" border size="small">
        <el-table-column prop="im_sender_id" label="IM 标识" min-width="120" />
        <el-table-column prop="nickname" label="成员" min-width="100" />
        <el-table-column label="操作" width="80">
          <template #default="{ row }"><el-button size="small" link type="danger" @click="unbind(row)">解绑</el-button></template>
        </el-table-column>
      </el-table>
    </el-drawer>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../utils/api'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()
const bots = ref([])
const tenants = ref([])
const departments = ref([])
const members = ref([])
const loading = ref(false)
const createVisible = ref(false)
const saving = ref(false)
const form = reactive({
  name: '',
  platform: 'webhook',
  tenant_id: '',
  scope_type: 'tenant',
  scope_id: '',
  mode: 'callback',
  tools_enabled: false
})
const identityVisible = ref(false)
const currentBot = ref(null)
const identities = ref([])
const bindForm = reactive({ im_sender_id: '', user_id: '' })

async function load() {
  loading.value = true
  try { bots.value = await api.get('/bots/scoped') } catch { /* ignore */ } finally { loading.value = false }
}

async function loadDepartments(tenantId = '') {
  if (auth.isSuperAdmin) {
    if (!tenantId) {
      departments.value = []
      return
    }
    try { departments.value = await api.get(`/admin/tenants/${tenantId}/departments`) } catch { departments.value = [] }
    return
  }
  try { departments.value = await api.get('/tenant/departments') } catch { departments.value = [] }
}

async function openCreate() {
  Object.assign(form, {
    name: '',
    platform: 'webhook',
    tenant_id: '',
    scope_type: 'tenant',
    scope_id: '',
    mode: 'callback',
    tools_enabled: false
  })
  if (auth.isSuperAdmin) {
    try { tenants.value = await api.get('/admin/tenants') } catch { tenants.value = [] }
  }
  await loadDepartments(form.tenant_id)
  createVisible.value = true
}

function onTenantChange(tenantId) {
  form.scope_id = ''
  loadDepartments(tenantId)
}

async function create() {
  if (!form.name.trim()) return ElMessage.warning('请输入名称')
  if (auth.isSuperAdmin && !form.tenant_id) return ElMessage.warning('请选择机器人所属公司')
  if (form.scope_type === 'department' && !form.scope_id) return ElMessage.warning('请选择部门')
  saving.value = true
  try {
    const payload = {
      name: form.name,
      platform: form.platform,
      scope_type: form.scope_type,
      scope_id: form.scope_type === 'department' ? form.scope_id : null,
      mode: form.mode,
      tools_enabled: form.tools_enabled
    }
    if (auth.isSuperAdmin) payload.tenant_id = form.tenant_id
    await api.post('/bots/scoped', payload)
    createVisible.value = false
    ElMessage.success('机器人已创建')
    await load()
  } catch { /* ignore */ } finally { saving.value = false }
}
async function toggle(row) {
  try { await api.patch(`/bots/scoped/${row.id}`, { enabled: !row.enabled }); await load() } catch { /* ignore */ }
}
async function remove(row) {
  try { await ElMessageBox.confirm(`删除机器人「${row.name}」？`, '提示', { type: 'warning' }) } catch { return }
  try { await api.delete(`/bots/scoped/${row.id}`); ElMessage.success('已删除'); await load() } catch { /* ignore */ }
}
async function openIdentity(row) {
  currentBot.value = row
  identityVisible.value = true
  bindForm.im_sender_id = ''; bindForm.user_id = ''
  try {
    const url = auth.isSuperAdmin
      ? `/admin/tenants/${row.tenant_id}/members`
      : '/tenant/members'
    members.value = await api.get(url)
  } catch { members.value = [] }
  await loadIdentities()
}
async function loadIdentities() {
  try { identities.value = await api.get(`/bots/scoped/${currentBot.value.id}/identities`) } catch { identities.value = [] }
}
async function bind() {
  try {
    await api.post(`/bots/scoped/${currentBot.value.id}/identities`, { ...bindForm })
    bindForm.im_sender_id = ''; bindForm.user_id = ''
    ElMessage.success('已绑定')
    await loadIdentities()
  } catch { /* ignore */ }
}
async function unbind(row) {
  try { await api.delete(`/bots/scoped/${currentBot.value.id}/identities/${row.id}`); await loadIdentities() } catch { /* ignore */ }
}
onMounted(load)
</script>

<style scoped>
.toolbar { display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
</style>
