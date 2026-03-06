import { useState, useRef, useEffect } from 'react'

interface StepInfo {
  id: string
  name: string
  desc: string
  icon: string
  status: 'pending' | 'running' | 'done' | 'error'
  duration_ms?: number
  thinking?: string
  output?: string
  error?: string
  toolCall?: any
  imageResults?: any[]
  isParallel?: boolean
}

interface ChatProps {
  onResult: (html: string, stepsLog: any[]) => void
}

const API_BASE = 'http://localhost:8080'

const STEP_IDS = ['router', 'neo4j_query', 'planner', 'image_gen', 'scene_gen', 'validator']

export default function Chat({ onResult }: ChatProps) {
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [steps, setSteps] = useState<StepInfo[]>([])
  const [expandedStep, setExpandedStep] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState('')
  const [errorMessage, setErrorMessage] = useState('')
  const [totalTime, setTotalTime] = useState(0)
  const [parallelActive, setParallelActive] = useState(false)
  const logEndRef = useRef<HTMLDivElement>(null)
  const stepsRef = useRef<StepInfo[]>([])

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [steps, statusMessage])

  const updateStep = (stepId: string, updates: Partial<StepInfo>) => {
    stepsRef.current = stepsRef.current.map(s => s.id === stepId ? { ...s, ...updates } : s)
    setSteps([...stepsRef.current])
  }

  const sendMessage = async () => {
    const text = input.trim()
    if (!text || loading) return

    setInput('')
    setLoading(true)
    setErrorMessage('')
    setTotalTime(0)
    setStatusMessage('正在启动 Agent Pipeline...')
    setExpandedStep(null)
    setParallelActive(false)

    const initialSteps = STEP_IDS.map(id => ({
      id,
      name: '',
      desc: '',
      icon: '',
      status: 'pending' as const,
    }))
    stepsRef.current = initialSteps
    setSteps(initialSteps)

    try {
      const resp = await fetch(`${API_BASE}/api/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text }),
      })

      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}: ${resp.statusText}`)
      }

      const reader = resp.body!.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        let currentEvent = ''
        for (const line of lines) {
          if (line.startsWith('event: ')) {
            currentEvent = line.slice(7).trim()
          } else if (line.startsWith('data: ') && currentEvent) {
            try {
              const data = JSON.parse(line.slice(6))
              handleSSEEvent(currentEvent, data)
            } catch {}
            currentEvent = ''
          }
        }
      }
    } catch (err: any) {
      setErrorMessage(`连接错误：${err.message}`)
      setStatusMessage('')
    } finally {
      setLoading(false)
    }
  }

  const handleSSEEvent = (event: string, data: any) => {
    switch (event) {
      case 'pipeline_start':
        setStatusMessage(`Pipeline 启动，共 ${data.total_steps} 步`)
        if (data.steps) {
          const newSteps = data.steps.map((s: any) => ({
            id: s.id,
            name: s.name,
            desc: s.desc,
            icon: s.icon,
            status: 'pending' as const,
          }))
          stepsRef.current = newSteps
          setSteps(newSteps)
        }
        break

      case 'step_start':
        updateStep(data.step, {
          status: 'running',
          name: data.name,
          desc: data.desc,
          icon: data.icon,
        })
        if (!parallelActive) {
          setStatusMessage(`${data.icon} ${data.name}：${data.desc}...`)
          setExpandedStep(data.step)
        }
        break

      case 'thinking':
        updateStep(data.step, { thinking: data.content })
        break

      case 'tool_call':
        updateStep(data.step, {
          toolCall: { tool: data.tool, details: data.details },
        })
        break

      case 'parallel_start':
        setParallelActive(true)
        setStatusMessage(`⚡ 并行执行：${data.message}`)
        updateStep('image_gen', { isParallel: true })
        updateStep('scene_gen', { isParallel: true })
        break

      case 'image_gen_progress':
        updateStep('image_gen', {
          imageResults: data.results,
          output: `图片生成进度：${data.done}/${data.total}`,
        })
        break

      case 'step_done':
        updateStep(data.step, {
          status: 'done',
          duration_ms: data.duration_ms,
          output: typeof data.output === 'string' ? data.output : JSON.stringify(data.output, null, 2),
        })
        if (data.step === 'scene_gen' || data.step === 'image_gen') {
          const current = stepsRef.current
          const imgDone = current.find(s => s.id === 'image_gen')?.status === 'done'
          const sceneDone = current.find(s => s.id === 'scene_gen')?.status === 'done'
          if (imgDone && sceneDone) {
            setParallelActive(false)
          }
        }
        break

      case 'step_error':
        updateStep(data.step, {
          status: data.fatal ? 'error' : 'done',
          duration_ms: data.duration_ms,
          error: data.error,
          output: data.traceback,
        })
        if (data.fatal) {
          setErrorMessage(`${data.step} 失败：${data.error}`)
        }
        break

      case 'pipeline_done':
        setTotalTime(data.total_time_ms || 0)
        if (data.error) {
          setErrorMessage(data.error)
          setStatusMessage('')
        } else {
          const imgInfo = data.image_count != null ? `，${data.image_count} 张图片` : ''
          setStatusMessage(`生成完成！耗时 ${(data.total_time_ms / 1000).toFixed(1)}s${imgInfo}`)
          if (data.html_code) {
            onResult(data.html_code, stepsRef.current.map(s => ({
              step: s.id,
              duration_ms: s.duration_ms || 0,
              output_preview: s.output?.slice(0, 80) || '',
            })))
          }
        }
        setExpandedStep(null)
        break

      case 'error':
        setErrorMessage(data.error || '未知错误')
        break
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  const getStepStatusIcon = (status: StepInfo['status']) => {
    switch (status) {
      case 'pending': return '⏳'
      case 'running': return '⚡'
      case 'done': return '✅'
      case 'error': return '❌'
    }
  }

  const parallelSteps = steps.filter(s => s.id === 'image_gen' || s.id === 'scene_gen')
  const nonParallelSteps = steps.filter(s => s.id !== 'image_gen' && s.id !== 'scene_gen')

  const renderStep = (step: StepInfo) => (
    <div key={step.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
      <div
        onClick={() => setExpandedStep(expandedStep === step.id ? null : step.id)}
        style={{
          display: 'flex', alignItems: 'center', gap: 10,
          padding: '10px 16px', cursor: 'pointer',
          background: step.status === 'running' ? '#eff6ff' : 'transparent',
          transition: 'background 0.2s',
        }}
      >
        <span style={{ fontSize: 16, width: 22, textAlign: 'center' }}>
          {step.status === 'running' ? (
            <span className="spinner">{step.icon || '⚡'}</span>
          ) : (
            getStepStatusIcon(step.status)
          )}
        </span>
        <div style={{ flex: 1 }}>
          <div style={{
            fontSize: 13, fontWeight: 600,
            color: step.status === 'running' ? '#2563eb' : step.status === 'error' ? '#ef4444' : '#334155',
          }}>
            {step.name || step.id}
          </div>
          {step.thinking && step.status === 'running' && (
            <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>{step.thinking}</div>
          )}
        </div>
        {step.duration_ms != null && step.status !== 'running' && (
          <span style={{ fontSize: 12, color: '#10b981', fontFamily: 'monospace', fontWeight: 600 }}>
            {step.duration_ms > 1000 ? `${(step.duration_ms / 1000).toFixed(1)}s` : `${step.duration_ms}ms`}
          </span>
        )}
        <span style={{ fontSize: 12, color: '#cbd5e1', transform: expandedStep === step.id ? 'rotate(90deg)' : 'none', transition: 'transform 0.2s' }}>
          ▶
        </span>
      </div>
      {expandedStep === step.id && (
        <div style={{ padding: '0 16px 12px 48px' }}>
          {step.thinking && (
            <DetailBlock label="💭 思考过程" content={step.thinking} color="#3b82f6" />
          )}
          {step.toolCall && (
            <DetailBlock
              label={`🔧 工具调用：${step.toolCall.tool}`}
              content={JSON.stringify(step.toolCall.details, null, 2)}
              color="#8b5cf6"
              mono
            />
          )}
          {step.imageResults && (
            <div style={{ marginTop: 8, borderLeft: '3px solid #f59e0b', paddingLeft: 10 }}>
              <div style={{ fontSize: 11, fontWeight: 600, color: '#f59e0b', marginBottom: 3 }}>🖼️ 生成图片</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {step.imageResults.map((img: any, idx: number) => (
                  <div key={idx} style={{
                    width: 80, height: 80, borderRadius: 6, overflow: 'hidden',
                    border: img.success ? '2px solid #10b981' : '2px solid #ef4444',
                  }}>
                    {img.success && img.url ? (
                      <img src={img.url} alt={`Step ${img.step}`} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                    ) : (
                      <div style={{ width: '100%', height: '100%', background: '#fef2f2', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, color: '#ef4444' }}>
                        失败
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
          {step.output && (
            <DetailBlock label="📤 输出" content={step.output} color="#10b981" mono />
          )}
          {step.error && (
            <DetailBlock label="❌ 错误" content={step.error} color="#ef4444" />
          )}
        </div>
      )}
    </div>
  )

  const plannerIdx = nonParallelSteps.findIndex(s => s.id === 'planner')
  const beforeParallel = nonParallelSteps.slice(0, plannerIdx + 1)
  const afterParallel = nonParallelSteps.slice(plannerIdx + 1)

  return (
    <div className="chat-panel" style={{ width: 480 }}>
      <div style={{ padding: '14px 16px', borderBottom: '1px solid #e2e8f0', background: '#f8fafc' }}>
        <div style={{ fontWeight: 700, fontSize: 15, color: '#1e293b' }}>Agent Pipeline V3</div>
        <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 2 }}>JSON DSL 架构：LLM 输出场景描述，固定引擎渲染</div>
      </div>

      <div style={{ flex: 1, overflowY: 'auto', padding: 0 }}>
        {steps.length === 0 ? (
          <div style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>
            <div style={{ fontSize: 40, marginBottom: 12 }}>🎬</div>
            <div>输入需求开始生成教学动画</div>
            <div style={{ fontSize: 13, marginTop: 8, color: '#cbd5e1' }}>
              例如："帮我做一个高中数学集合的交互式教学动画"
            </div>
          </div>
        ) : (
          <div style={{ padding: '8px 0' }}>
            {beforeParallel.map(renderStep)}

            {parallelSteps.length > 0 && (
              <div style={{
                margin: '4px 12px',
                border: parallelActive ? '2px solid #3b82f6' : '1px solid #e2e8f0',
                borderRadius: 8,
                background: parallelActive ? '#f0f7ff' : 'transparent',
                transition: 'all 0.3s',
              }}>
                <div style={{
                  padding: '6px 12px', fontSize: 11, fontWeight: 600,
                  color: parallelActive ? '#2563eb' : '#94a3b8',
                  borderBottom: '1px solid #e2e8f0',
                  display: 'flex', alignItems: 'center', gap: 6,
                }}>
                  {parallelActive && <span className="spinner">⚡</span>}
                  并行执行
                </div>
                {parallelSteps.map(renderStep)}
              </div>
            )}

            {afterParallel.map(renderStep)}
          </div>
        )}

        {statusMessage && (
          <div style={{ padding: '10px 16px', fontSize: 13, color: '#2563eb', background: '#eff6ff', borderTop: '1px solid #dbeafe' }}>
            {statusMessage}
          </div>
        )}
        {errorMessage && (
          <div style={{ padding: '10px 16px', fontSize: 13, color: '#ef4444', background: '#fef2f2', borderTop: '1px solid #fecaca' }}>
            {errorMessage}
          </div>
        )}
        {totalTime > 0 && !errorMessage && (
          <div style={{ padding: '8px 16px', fontSize: 12, color: '#64748b', background: '#f8fafc', borderTop: '1px solid #e2e8f0', fontFamily: 'monospace' }}>
            总耗时：{(totalTime / 1000).toFixed(1)}s
          </div>
        )}
        <div ref={logEndRef} />
      </div>

      <div className="chat-input-area">
        <input
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="输入教学动画需求..."
          disabled={loading}
        />
        <button onClick={sendMessage} disabled={loading}>
          {loading ? '生成中...' : '发送'}
        </button>
      </div>

      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.4; }
        }
        .spinner {
          display: inline-block;
          animation: pulse 1.2s ease-in-out infinite;
        }
      `}</style>
    </div>
  )
}

function DetailBlock({ label, content, color, mono }: { label: string; content: string; color: string; mono?: boolean }) {
  const [collapsed, setCollapsed] = useState(content.length > 300)
  const displayContent = collapsed ? content.slice(0, 300) + '...' : content

  return (
    <div style={{ marginTop: 8, borderLeft: `3px solid ${color}`, paddingLeft: 10 }}>
      <div style={{ fontSize: 11, fontWeight: 600, color, marginBottom: 3 }}>{label}</div>
      <pre style={{
        fontSize: 11, color: '#475569', lineHeight: 1.5, margin: 0, whiteSpace: 'pre-wrap', wordBreak: 'break-all',
        fontFamily: mono ? "'Consolas', 'Courier New', monospace" : 'inherit',
        background: '#f8fafc', padding: 8, borderRadius: 6, maxHeight: 300, overflowY: 'auto',
      }}>
        {displayContent}
      </pre>
      {content.length > 300 && (
        <button
          onClick={() => setCollapsed(!collapsed)}
          style={{ fontSize: 11, color, border: 'none', background: 'none', cursor: 'pointer', padding: '2px 0', marginTop: 2 }}
        >
          {collapsed ? '展开全部' : '收起'}
        </button>
      )}
    </div>
  )
}
