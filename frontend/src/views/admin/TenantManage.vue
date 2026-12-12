<template>
  <div class="page">
    <h2 class="page-title">公司管理</h2>
    <p class="page-desc">平台超管管理所有公司（租户）：新建 / 改名 / 套餐 / 启停 / 删除，以及公司成员管理。</p>

    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新建公司</el-button>
      <el-button @click="load">刷新</el-button>
    </div>

    <el-table :data="tenants" v-loading="loading" border stripe>
      <el-table-column prop="name" label="公司名称" min-width="160" />
      <el-table-column prop="plan" label="套餐" width="100" />
      <el-table-column prop="member_count" label="成员数" width="90" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="300" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="openMembers(row)">成员</el-button>
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
          <el-button size="small" :type="row.is_active ? 'warning' : 'success'" @click="toggle(row)">
            {{ row.is_active ? '停用' : '启用' }}
          </el-button>
          <el-button size="small" type="danger" @click="askDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="formVisible" :title="form.id ? '编辑公司' : '新建公司'" width="420px">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="套餐">
          <el-select v-model="form.plan" style="width: 100%">
            <el-option label="免费" value="free" />
            <el-option label="专业" value="pro" />
            <el-option label="企业" value="enterprise" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveForm">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deleteVisible" title="删除公司" width="420px">
      <el-alert type="error" :closable="false" title="此操作将永久删除该公司及其全部数据（成员、会话、知识库、配置等），不可恢复。" />
      <p style="margin: 12px 0 6px">请输入公司名称 <b>{{ deleteTarget?.name }}</b> 以确认：</p>
      <el-input v-model="confirmName" placeholder="输入公司名称" />
      <template #footer>
        <el-button @click="deleteVisible = false">取消</el-button>
        <el-button type="danger" :loading="deleting" :disabled="confirmName !== deleteTarget?.name" @click="doDelete">
          永久删除
        </el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="membersVisible" :title="`成员管理 · ${currentTenant?.name || ''}`" size="560px">
      <div class="toolbar">
        <el-button type="primary" size="small" @click="memberFormVisible = true">添加成员</el-button>
      </div>
      <el-table :data="members" v-loading="membersLoading" border size="small">
        <el-table-column prop="username" label="账号" min-width="120" />
        <el-table-column prop="nickname" label="昵称" min-width="100" />
        <el-table-column prop="role" label="角色" width="110" />
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button size="small" @click="askReset(row)">重置密码</el-button>
            <el-button size="small" type="danger" @click="removeMember(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-drawer>

    <el-dialog v-model="memberFormVisible" title="添加成员" width="420px" append-to-body>
      <el-form label-width="80px">
        <el-form-item label="账号"><el-input v-model="memberForm.username" /></el-form-item>
        <el-form-item label="昵称"><el-input v-model="memberForm.nickname" /></el-form-item>
        <el-form-item label="密码"><el-input v-model="memberForm.password" type="password" show-password /></el-form-item>
        <el-form-item label="角色">
          <el-select v-model="memberForm.role" style="width: 100%">
            <el-option label="普通用户" value="user" />
            <el-option label="管理员" value="admin" />
            <el-option label="超级管理员" value="super_admin" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="memberFormVisible = false">取消</el-button>
        <el-button type="primary" :loading="memberSaving" @click="createMember">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../utils/api'

const tenants = ref([])
const loading = ref(false)
const formVisible = ref(false)
const saving = ref(false)
const form = reactive({ id: '', name: '', plan: 'free' })
const deleteVisible = ref(false)
const deleteTarget = ref(null)
const confirmName = ref('')
const deleting = ref(false)

const membersVisible = ref(false)
const membersLoading = ref(false)
const currentTenant = ref(null)
const members = ref([])
const memberFormVisible = ref(false)
const memberSaving = ref(false)
const memberForm = reactive({ username: '', nickname: '', password: '', role: 'user' })

async function load() {
  loading.value = true
  try { tenants.value = await api.get('/admin/tenants') } catch { /* ignore */ } finally { loading.value = false }
}
function openCreate() { Object.assign(form, { id: '', name: '', plan: 'free' }); formVisible.value = true }
function openEdit(row) { Object.assign(form, { id: row.id, name: row.name, plan: row.plan }); formVisible.value = true }
async function saveForm() {
  if (!form.name.trim()) return ElMessage.warning('请输入公司名称')
  saving.value = true
  try {
    if (form.id) await api.put(`/admin/tenants/${form.id}`, { name: form.name, plan: form.plan })
    else await api.post('/admin/tenants', { name: form.name, plan: form.plan })
    formVisible.value = false
    ElMessage.success('已保存')
    await load()
  } catch { /* ignore */ } finally { saving.value = false }
}
async function toggle(row) {
  try {
    await api.put(`/admin/tenants/${row.id}`, { is_active: !row.is_active })
    ElMessage.success(row.is_active ? '已停用' : '已启用')
    await load()
  } catch { /* ignore */ }
}
function askDelete(row) { deleteTarget.value = row; confirmName.value = ''; deleteVisible.value = true }
async function doDelete() {
  deleting.value = true
  try {
    await api.delete(`/admin/tenants/${deleteTarget.value.id}`, { data: { confirm_name: confirmName.value } })
    deleteVisible.value = false
    ElMessage.success('公司已删除')
    await load()
  } catch { /* ignore */ } finally { deleting.value = false }
}

async function openMembers(row) {
  currentTenant.value = row
  membersVisible.value = true
  membersLoading.value = true
  try { members.value = await api.get(`/admin/tenants/${row.id}/members`) } catch { /* ignore */ } finally { membersLoading.value = false }
}
async function createMember() {
  if (!memberForm.username.trim() || !memberForm.password) return ElMessage.warning('账号与密码必填')
  memberSaving.value = true
  try {
    await api.post(`/admin/tenants/${currentTenant.value.id}/members`, { ...memberForm })
    memberFormVisible.value = false
    Object.assign(memberForm, { username: '', nickname: '', password: '', role: 'user' })
    ElMessage.success('成员已创建')
    await openMembers(currentTenant.value)
    await load()
  } catch { /* ignore */ } finally { memberSaving.value = false }
}
async function removeMember(row) {
  try {
    await ElMessageBox.confirm(`确认删除成员 ${row.username}？`, '提示', { type: 'warning' })
  } catch { return }
  try {
    await api.delete(`/admin/tenants/${currentTenant.value.id}/members/${row.id}`)
    ElMessage.success('成员已删除')
    await openMembers(currentTenant.value)
    await load()
  } catch { /* ignore */ }
}
async function askReset(row) {
  let value
  try {
    const r = await ElMessageBox.prompt(`为 ${row.username} 设置新密码`, '重置密码', { inputType: 'password' })
    value = r.value
  } catch { return }
  if (!value) return
  try {
    await api.post(`/admin/tenants/${currentTenant.value.id}/members/${row.id}/reset-password`, { new_password: value })
    ElMessage.success('密码已重置')
  } catch { /* ignore */ }
}
onMounted(load)
</script>

<style scoped>
.toolbar { display: flex; gap: 8px; margin-bottom: 12px; }
</style>