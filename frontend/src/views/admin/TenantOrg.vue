<template>
  <div class="page">
    <h2 class="page-title">公司组织架构</h2>
    <p class="page-desc">管理部门（支持嵌套），并把成员归入部门。部门用于文件共享与知识库共享的范围。</p>

    <el-row :gutter="16">
      <el-col :span="10">
        <div class="panel">
          <div class="panel-head">
            <span>部门</span>
            <el-button type="primary" size="small" @click="openDept()">新建部门</el-button>
          </div>
          <el-table :data="departments" v-loading="deptLoading" border size="small">
            <el-table-column prop="name" label="名称" min-width="120" />
            <el-table-column prop="member_count" label="成员" width="70" />
            <el-table-column label="操作" width="120">
              <template #default="{ row }">
                <el-button size="small" link @click="openDept(row)">编辑</el-button>
                <el-button size="small" link type="danger" @click="removeDept(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>
      <el-col :span="14">
        <div class="panel">
          <div class="panel-head"><span>成员部门归属</span></div>
          <el-table :data="members" v-loading="memberLoading" border size="small">
            <el-table-column prop="username" label="账号" min-width="110" />
            <el-table-column prop="nickname" label="昵称" min-width="90" />
            <el-table-column label="部门" min-width="160">
              <template #default="{ row }">
                <el-select
                  :model-value="row.department_id || ''"
                  size="small" placeholder="未分配" clearable
                  @change="(v) => assign(row, v)"
                >
                  <el-option label="未分配" value="" />
                  <el-option v-for="d in departments" :key="d.id" :label="d.name" :value="d.id" />
                </el-select>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>
    </el-row>

    <el-dialog v-model="deptVisible" :title="deptForm.id ? '编辑部门' : '新建部门'" width="400px">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="deptForm.name" /></el-form-item>
        <el-form-item label="上级部门">
          <el-select v-model="deptForm.parent_id" clearable placeholder="无（一级部门）" style="width: 100%">
            <el-option v-for="d in departments.filter(x => x.id !== deptForm.id)" :key="d.id" :label="d.name" :value="d.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="deptVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveDept">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../utils/api'

const departments = ref([])
const members = ref([])
const deptLoading = ref(false)
const memberLoading = ref(false)
const deptVisible = ref(false)
const saving = ref(false)
const deptForm = reactive({ id: '', name: '', parent_id: '' })

async function loadDepts() {
  deptLoading.value = true
  try { departments.value = await api.get('/tenant/departments') } catch { /* ignore */ } finally { deptLoading.value = false }
}
async function loadMembers() {
  memberLoading.value = true
  try { members.value = await api.get('/tenant/members') } catch { /* ignore */ } finally { memberLoading.value = false }
}
function openDept(row) {
  Object.assign(deptForm, row ? { id: row.id, name: row.name, parent_id: row.parent_id || '' } : { id: '', name: '', parent_id: '' })
  deptVisible.value = true
}
async function saveDept() {
  if (!deptForm.name.trim()) return ElMessage.warning('请输入部门名称')
  saving.value = true
  try {
    const payload = { name: deptForm.name, parent_id: deptForm.parent_id || null }
    if (deptForm.id) await api.put(`/tenant/departments/${deptForm.id}`, payload)
    else await api.post('/tenant/departments', payload)
    deptVisible.value = false
    ElMessage.success('已保存')
    await loadDepts()
  } catch { /* ignore */ } finally { saving.value = false }
}
async function removeDept(row) {
  try { await ElMessageBox.confirm(`删除部门「${row.name}」？成员将变为未分配。`, '提示', { type: 'warning' }) } catch { return }
  try {
    await api.delete(`/tenant/departments/${row.id}`)
    ElMessage.success('部门已删除')
    await loadDepts(); await loadMembers()
  } catch { /* ignore */ }
}
async function assign(row, deptId) {
  try {
    await api.put(`/tenant/members/${row.id}/department`, { department_id: deptId || null })
    row.department_id = deptId || null
    ElMessage.success('已调整部门')
    await loadDepts()
  } catch { /* ignore */ }
}
onMounted(() => { loadDepts(); loadMembers() })
</script>

<style scoped>
.panel { border: 1px solid var(--app-border); border-radius: 12px; padding: 12px; background: #fff; }
.panel-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; font-weight: 600; }
</style>