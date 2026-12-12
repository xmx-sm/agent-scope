<template>
  <div class="page">
    <h2 class="page-title">机器人进程管理</h2>
    <p class="page-desc">平台超管控制长连接机器人的独立进程：启动 / 停止 / 重启 / 全部停止，查看运行状态、PID、消息数与错误。</p>

    <div class="toolbar">
      <el-button @click="load">刷新</el-button>
      <el-button type="danger" @click="shutdownAll">全部停止</el-button>
    </div>

    <el-table :data="workers" v-loading="loading" border stripe>
      <el-table-column prop="bot_name" label="机器人" min-width="140" />
      <el-table-column prop="platform" label="平台" width="100" />
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="{ running: 'success', stopped: 'info', error: 'danger' }[row.status] || 'info'">
            {{ { running: '运行中', stopped: '已停止', error: '异常' }[row.status] || row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="pid" label="PID" width="90" />
      <el-table-column prop="messages_processed" label="消息数" width="90" />
      <el-table-column prop="restart_count" label="重启" width="70" />
      <el-table-column prop="node" label="节点" min-width="110" />
      <el-table-column prop="last_error" label="最近错误" min-width="180" show-overflow-tooltip />
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button size="small" type="success" :disabled="row.status === 'running'" @click="act(row, 'start')">启动</el-button>
          <el-button size="small" type="warning" :disabled="row.status !== 'running'" @click="act(row, 'stop')">停止</el-button>
          <el-button size="small" @click="act(row, 'restart')">重启</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="!workers.length && !loading" description="暂无长连接机器人进程" :image-size="60" />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../utils/api'

const workers = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  try { workers.value = await api.get('/admin/bot-workers') } catch { /* ignore */ } finally { loading.value = false }
}
async function act(row, action) {
  try {
    await api.post(`/admin/bot-workers/${row.bot_id}/${action}`)
    ElMessage.success('操作成功')
    await load()
  } catch { /* ignore */ }
}
async function shutdownAll() {
  try { await ElMessageBox.confirm('停止全部长连接机器人进程？', '提示', { type: 'warning' }) } catch { return }
  try {
    const d = await api.post('/admin/bot-workers/shutdown-all')
    ElMessage.success(`已停止 ${d.stopped} 个进程`)
    await load()
  } catch { /* ignore */ }
}
onMounted(load)
</script>

<style scoped>
.toolbar { display: flex; gap: 8px; margin-bottom: 12px; }
</style>