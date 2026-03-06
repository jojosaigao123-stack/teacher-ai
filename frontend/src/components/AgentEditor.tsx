import { useCallback, useEffect, useMemo, useState, type DragEvent } from 'react'
import {
  ReactFlow,
  addEdge,
  useNodesState,
  useEdgesState,
  Controls,
  Background,
  MiniMap,
  BackgroundVariant,
  MarkerType,
  Handle,
  Position,
  type Connection,
  type Node,
  type Edge,
  type NodeMouseHandler,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'

const API_BASE = 'http://localhost:8080'

interface AgentNodeData extends Record<string, unknown> {
  agentId: string
  label: string
  prompt: string
  model: string
  description: string
  color: string
}

const AGENT_TEMPLATES: Record<string, { label: string; description: string; color: string; prompt: string }> = {
  router: { label: 'RouterAgent', description: '意图分类路由', color: '#ef4444', prompt: 'router' },
  info_confirm: { label: 'InfoConfirmAgent', description: '信息确认补全', color: '#f59e0b', prompt: 'info_confirm' },
  kg_search: { label: 'KGSearchAgent', description: '知识图谱检索', color: '#10b981', prompt: 'kg_search' },
  planner: { label: 'PlannerAgent', description: '动画分镜规划', color: '#3b82f6', prompt: 'planner' },
  codegen: { label: 'CodeGenAgent', description: 'p5.js 代码生成', color: '#8b5cf6', prompt: 'codegen' },
  reviewer: { label: 'ReviewerAgent', description: '代码审查修复', color: '#ec4899', prompt: 'reviewer' },
  custom: { label: '自定义Agent', description: '自定义处理节点', color: '#6b7280', prompt: '' },
}

function AgentNode({ data, selected }: NodeProps<Node<AgentNodeData>>) {
  const d = data as AgentNodeData
  return (
    <div
      style={{
        padding: '10px 14px',
        background: 'white',
        border: `2px solid ${d.color}`,
        borderRadius: 12,
        minWidth: 190,
        textAlign: 'center',
        boxShadow: selected ? `0 0 0 3px ${d.color}44` : '0 2px 8px rgba(0,0,0,0.06)',
        transition: 'box-shadow 0.2s',
      }}
    >
      <Handle type="target" position={Position.Top} style={{ background: d.color }} />
      <div style={{ fontSize: 13, fontWeight: 700, color: d.color }}>{d.label}</div>
      <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 3 }}>{d.description}</div>
      <div style={{ fontSize: 10, color: '#cbd5e1', marginTop: 2 }}>
        prompt: {d.prompt} | {d.model}
      </div>
      <Handle type="source" position={Position.Bottom} style={{ background: d.color }} />
    </div>
  )
}

function serverToFlow(data: any): { nodes: Node<AgentNodeData>[]; edges: Edge[] } {
  const nodes: Node<AgentNodeData>[] = (data.nodes || []).map((n: any) => ({
    id: n.id,
    type: 'agentNode',
    position: n.position || { x: 250, y: 0 },
    data: {
      agentId: n.id,
      label: n.label || n.id,
      prompt: n.prompt || n.id,
      model: n.model || 'qwen-max',
      description: AGENT_TEMPLATES[n.id]?.description || n.description || '',
      color: AGENT_TEMPLATES[n.id]?.color || '#6b7280',
    },
  }))
  const edges: Edge[] = (data.edges || []).map((e: any, i: number) => ({
    id: `e-${e.source}-${e.target}`,
    source: e.source,
    target: e.target,
    animated: true,
    markerEnd: { type: MarkerType.ArrowClosed, color: '#94a3b8' },
    style: { stroke: '#94a3b8', strokeWidth: 2 },
  }))
  return { nodes, edges }
}

export default function AgentEditor() {
  const [nodes, setNodes, onNodesChange] = useNodesState<Node<AgentNodeData>>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([])
  const [status, setStatus] = useState('')
  const [selectedNode, setSelectedNode] = useState<Node<AgentNodeData> | null>(null)
  const [editForm, setEditForm] = useState({ label: '', prompt: '', model: '', description: '' })
  const [nodeCounter, setNodeCounter] = useState(10)
  const [rightTab, setRightTab] = useState<'config' | 'prompt'>('config')
  const [promptYaml, setPromptYaml] = useState('')
  const [promptLoading, setPromptLoading] = useState(false)
  const [promptStatus, setPromptStatus] = useState('')

  useEffect(() => {
    fetch(`${API_BASE}/api/agents/workflow`)
      .then((r) => r.json())
      .then((data) => {
        const { nodes: flowNodes, edges: flowEdges } = serverToFlow(data)
        setNodes(flowNodes)
        setEdges(flowEdges)
      })
      .catch(() => setStatus('加载失败'))
  }, [])

  const onConnect = useCallback(
    (conn: Connection) =>
      setEdges((eds) =>
        addEdge(
          {
            ...conn,
            animated: true,
            markerEnd: { type: MarkerType.ArrowClosed, color: '#94a3b8' },
            style: { stroke: '#94a3b8', strokeWidth: 2 },
          },
          eds,
        ),
      ),
    [setEdges],
  )

  const loadPromptYaml = async (promptName: string) => {
    if (!promptName) { setPromptYaml(''); return }
    setPromptLoading(true)
    setPromptStatus('')
    try {
      const r = await fetch(`${API_BASE}/api/prompts/${promptName}`)
      if (r.ok) {
        const data = await r.json()
        setPromptYaml(data.raw_yaml || '')
      } else {
        setPromptYaml(`# 提示词模板 "${promptName}" 不存在\n# 可在此创建新的提示词\nname: ${promptName}\nversion: "1.0"\ndescription: ""\n\nsystem: |\n  在此编写系统提示词...\n`)
      }
    } catch {
      setPromptYaml('# 加载失败')
    } finally {
      setPromptLoading(false)
    }
  }

  const savePromptYaml = async () => {
    const promptName = editForm.prompt
    if (!promptName) return
    setPromptStatus('保存中...')
    try {
      const r = await fetch(`${API_BASE}/api/prompts/${promptName}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ raw_yaml: promptYaml }),
      })
      if (r.ok) {
        setPromptStatus('已保存!')
      } else {
        const err = await r.json()
        setPromptStatus(`保存失败: ${err.detail || '未知错误'}`)
      }
    } catch {
      setPromptStatus('保存失败')
    }
    setTimeout(() => setPromptStatus(''), 3000)
  }

  const onNodeClick: NodeMouseHandler<Node<AgentNodeData>> = useCallback((_event, node) => {
    setSelectedNode(node)
    const d = node.data as AgentNodeData
    setEditForm({
      label: String(d.label || ''),
      prompt: d.prompt || '',
      model: d.model || 'qwen-max',
      description: d.description || '',
    })
    setRightTab('config')
    loadPromptYaml(d.prompt || '')
  }, [])

  const handleUpdateNode = () => {
    if (!selectedNode) return
    setNodes((nds) =>
      nds.map((n) =>
        n.id === selectedNode.id
          ? {
              ...n,
              data: {
                ...n.data,
                label: editForm.label,
                prompt: editForm.prompt,
                model: editForm.model,
                description: editForm.description,
              } as AgentNodeData,
            }
          : n,
      ),
    )
    setStatus('已更新节点')
    setTimeout(() => setStatus(''), 1500)
  }

  const handleDeleteNode = () => {
    if (!selectedNode) return
    setNodes((nds) => nds.filter((n) => n.id !== selectedNode.id))
    setEdges((eds) => eds.filter((e) => e.source !== selectedNode.id && e.target !== selectedNode.id))
    setSelectedNode(null)
    setStatus('已删除节点')
    setTimeout(() => setStatus(''), 1500)
  }

  const handleSave = async () => {
    const config = {
      nodes: nodes.map((n) => ({
        id: n.id,
        type: 'agent',
        label: (n.data as AgentNodeData).label,
        prompt: (n.data as AgentNodeData).prompt,
        model: (n.data as AgentNodeData).model,
        description: (n.data as AgentNodeData).description,
        position: n.position,
      })),
      edges: edges.map((e) => ({ source: e.source, target: e.target })),
    }
    try {
      await fetch(`${API_BASE}/api/agents/workflow`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
      })
      setStatus('已保存!')
      setTimeout(() => setStatus(''), 2000)
    } catch {
      setStatus('保存失败')
    }
  }

  const handleDragStart = (e: DragEvent, agentType: string) => {
    e.dataTransfer.setData('agentType', agentType)
    e.dataTransfer.effectAllowed = 'move'
  }

  const handleDrop = useCallback(
    (e: DragEvent) => {
      e.preventDefault()
      const agentType = e.dataTransfer.getData('agentType')
      if (!agentType) return

      const tpl = AGENT_TEMPLATES[agentType]
      if (!tpl) return

      const reactFlowBounds = (e.target as HTMLElement).closest('.react-flow')?.getBoundingClientRect()
      if (!reactFlowBounds) return

      const x = e.clientX - reactFlowBounds.left
      const y = e.clientY - reactFlowBounds.top

      const newId = `${agentType}_${nodeCounter}`
      setNodeCounter((c) => c + 1)

      const newNode: Node<AgentNodeData> = {
        id: newId,
        type: 'agentNode',
        position: { x, y },
        data: {
          agentId: newId,
          label: tpl.label,
          prompt: tpl.prompt,
          model: 'qwen-max',
          description: tpl.description,
          color: tpl.color,
        },
      }
      setNodes((nds) => [...nds, newNode])
    },
    [nodeCounter, setNodes],
  )

  const handleDragOver = (e: DragEvent) => {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
  }

  const nodeTypes = useMemo(() => ({ agentNode: AgentNode }), [])
  const nodeColor = (node: Node) => (node.data as AgentNodeData)?.color || '#6b7280'

  return (
    <div style={{ display: 'flex', height: '100%' }}>
      {/* Left: Agent palette */}
      <div style={panelStyle}>
        <div style={{ padding: '16px 14px 8px', borderBottom: '1px solid #e2e8f0' }}>
          <div style={{ fontWeight: 700, fontSize: 15, color: '#1e293b', marginBottom: 4 }}>Agent 面板</div>
          <div style={{ fontSize: 12, color: '#94a3b8' }}>拖拽到画布添加节点</div>
        </div>
        <div style={{ padding: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
          {Object.entries(AGENT_TEMPLATES).map(([key, tpl]) => (
            <div
              key={key}
              draggable
              onDragStart={(e) => handleDragStart(e, key)}
              style={{
                padding: '10px 12px',
                background: 'white',
                border: `2px solid ${tpl.color}`,
                borderRadius: 10,
                cursor: 'grab',
                transition: 'box-shadow 0.2s, transform 0.2s',
              }}
              onMouseEnter={(e) => {
                ;(e.currentTarget as HTMLElement).style.boxShadow = `0 4px 12px ${tpl.color}33`
                ;(e.currentTarget as HTMLElement).style.transform = 'translateY(-1px)'
              }}
              onMouseLeave={(e) => {
                ;(e.currentTarget as HTMLElement).style.boxShadow = 'none'
                ;(e.currentTarget as HTMLElement).style.transform = 'none'
              }}
            >
              <div style={{ fontWeight: 600, fontSize: 13, color: tpl.color }}>{tpl.label}</div>
              <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 2 }}>{tpl.description}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Center: Canvas */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
        <div style={toolbarStyle}>
          <span style={{ fontWeight: 700, fontSize: 15, color: '#1e293b' }}>Agent Workflow Editor</span>
          <button onClick={handleSave} style={btnStyle}>
            保存配置
          </button>
          <button onClick={() => setSelectedNode(null)} style={btnStyle}>
            取消选择
          </button>
          {status && <span style={{ fontSize: 13, color: '#10b981', fontWeight: 600 }}>{status}</span>}
          <span style={{ marginLeft: 'auto', fontSize: 12, color: '#94a3b8' }}>
            左侧拖入新节点 | 节点间拖拽连线 | 点击节点编辑
          </span>
        </div>
        <div style={{ flex: 1 }} onDrop={handleDrop} onDragOver={handleDragOver}>
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={onNodeClick}
            fitView
            deleteKeyCode="Delete"
          >
            <Controls />
            <Background variant={BackgroundVariant.Dots} gap={16} size={1} />
            <MiniMap nodeColor={nodeColor} style={{ borderRadius: 8 }} />
          </ReactFlow>
        </div>
      </div>

      {/* Right: Detail/edit panel */}
      {selectedNode && (
        <div style={detailPanelStyle}>
          {/* Tab header */}
          <div style={{ display: 'flex', borderBottom: '1px solid #e2e8f0' }}>
            <button
              onClick={() => setRightTab('config')}
              style={{
                flex: 1, padding: '12px 0', border: 'none', fontSize: 13, fontWeight: 600, cursor: 'pointer',
                background: rightTab === 'config' ? 'white' : '#f8fafc',
                color: rightTab === 'config' ? '#2563eb' : '#94a3b8',
                borderBottom: rightTab === 'config' ? '2px solid #2563eb' : '2px solid transparent',
              }}
            >
              节点配置
            </button>
            <button
              onClick={() => setRightTab('prompt')}
              style={{
                flex: 1, padding: '12px 0', border: 'none', fontSize: 13, fontWeight: 600, cursor: 'pointer',
                background: rightTab === 'prompt' ? 'white' : '#f8fafc',
                color: rightTab === 'prompt' ? '#8b5cf6' : '#94a3b8',
                borderBottom: rightTab === 'prompt' ? '2px solid #8b5cf6' : '2px solid transparent',
              }}
            >
              提示词编辑
            </button>
          </div>

          {rightTab === 'config' ? (
            <>
              <div style={{ padding: '12px 14px 6px' }}>
                <div style={{ fontSize: 12, color: '#94a3b8' }}>ID: {selectedNode.id}</div>
              </div>
              <div style={{ padding: '0 14px 14px', display: 'flex', flexDirection: 'column', gap: 14, flex: 1, overflowY: 'auto' }}>
                <FieldGroup label="名称">
                  <input value={editForm.label} onChange={(e) => setEditForm({ ...editForm, label: e.target.value })} style={inputStyle} />
                </FieldGroup>
                <FieldGroup label="提示词模板名">
                  <input value={editForm.prompt} onChange={(e) => setEditForm({ ...editForm, prompt: e.target.value })} style={inputStyle} />
                </FieldGroup>
                <FieldGroup label="模型">
                  <select value={editForm.model} onChange={(e) => setEditForm({ ...editForm, model: e.target.value })} style={inputStyle}>
                    <option value="qwen-max">qwen-max</option>
                    <option value="qwen-plus">qwen-plus</option>
                    <option value="qwen-turbo">qwen-turbo</option>
                    <option value="qwen-long">qwen-long</option>
                  </select>
                </FieldGroup>
                <FieldGroup label="描述">
                  <textarea value={editForm.description} onChange={(e) => setEditForm({ ...editForm, description: e.target.value })} style={{ ...inputStyle, minHeight: 60, resize: 'vertical' }} />
                </FieldGroup>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: '#475569' }}>连接信息</div>
                  <div style={{ fontSize: 12, color: '#64748b' }}>
                    入边：{edges.filter((e) => e.target === selectedNode.id).map((e) => e.source).join(', ') || '无'}
                  </div>
                  <div style={{ fontSize: 12, color: '#64748b' }}>
                    出边：{edges.filter((e) => e.source === selectedNode.id).map((e) => e.target).join(', ') || '无'}
                  </div>
                </div>
              </div>
              <div style={{ padding: 14, borderTop: '1px solid #e2e8f0', display: 'flex', gap: 8 }}>
                <button onClick={handleUpdateNode} style={{ ...btnStyle, flex: 1, background: '#2563eb', color: 'white', border: 'none' }}>
                  保存修改
                </button>
                <button onClick={handleDeleteNode} style={{ ...btnStyle, background: '#fef2f2', color: '#ef4444', borderColor: '#fecaca' }}>
                  删除
                </button>
              </div>
            </>
          ) : (
            <>
              <div style={{ padding: '12px 14px 6px' }}>
                <div style={{ fontSize: 13, fontWeight: 600, color: '#8b5cf6' }}>
                  {editForm.prompt}.yaml
                </div>
                <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 2 }}>
                  编辑后点击保存，Agent 下次运行时生效
                </div>
              </div>
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', padding: '0 14px 14px', minHeight: 0 }}>
                {promptLoading ? (
                  <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8' }}>加载中...</div>
                ) : (
                  <textarea
                    value={promptYaml}
                    onChange={(e) => setPromptYaml(e.target.value)}
                    spellCheck={false}
                    style={{
                      flex: 1,
                      width: '100%',
                      padding: 10,
                      border: '1px solid #d1d5db',
                      borderRadius: 8,
                      fontSize: 12,
                      fontFamily: "'Consolas', 'Courier New', monospace",
                      lineHeight: 1.6,
                      resize: 'none',
                      outline: 'none',
                      background: '#1e293b',
                      color: '#e2e8f0',
                      minHeight: 300,
                    }}
                  />
                )}
              </div>
              <div style={{ padding: '10px 14px', borderTop: '1px solid #e2e8f0', display: 'flex', gap: 8, alignItems: 'center' }}>
                <button
                  onClick={savePromptYaml}
                  style={{ ...btnStyle, flex: 1, background: '#8b5cf6', color: 'white', border: 'none' }}
                >
                  保存提示词
                </button>
                <button
                  onClick={() => loadPromptYaml(editForm.prompt)}
                  style={btnStyle}
                >
                  重新加载
                </button>
                {promptStatus && (
                  <span style={{ fontSize: 12, color: promptStatus.includes('失败') ? '#ef4444' : '#10b981', fontWeight: 600 }}>
                    {promptStatus}
                  </span>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}

function FieldGroup({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div style={{ fontSize: 12, fontWeight: 600, color: '#475569', marginBottom: 4 }}>{label}</div>
      {children}
    </div>
  )
}

const panelStyle: React.CSSProperties = {
  width: 210,
  background: '#f8fafc',
  borderRight: '1px solid #e2e8f0',
  display: 'flex',
  flexDirection: 'column',
  overflowY: 'auto',
}

const detailPanelStyle: React.CSSProperties = {
  width: 380,
  background: 'white',
  borderLeft: '1px solid #e2e8f0',
  display: 'flex',
  flexDirection: 'column',
}

const toolbarStyle: React.CSSProperties = {
  padding: '10px 16px',
  background: 'white',
  borderBottom: '1px solid #e2e8f0',
  display: 'flex',
  gap: 10,
  alignItems: 'center',
}

const btnStyle: React.CSSProperties = {
  padding: '7px 16px',
  border: '1px solid #d1d5db',
  borderRadius: 8,
  background: 'white',
  fontSize: 13,
  cursor: 'pointer',
}

const inputStyle: React.CSSProperties = {
  width: '100%',
  padding: '8px 10px',
  border: '1px solid #d1d5db',
  borderRadius: 8,
  fontSize: 13,
  outline: 'none',
  fontFamily: 'inherit',
}
