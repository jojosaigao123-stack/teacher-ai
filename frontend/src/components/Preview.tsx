import { useState, useRef, useEffect } from 'react'

interface PreviewProps {
  htmlCode: string
  stepsLog: any[]
}

export default function Preview({ htmlCode, stepsLog }: PreviewProps) {
  const iframeRef = useRef<HTMLIFrameElement>(null)

  useEffect(() => {
    if (htmlCode && iframeRef.current) {
      const blob = new Blob([htmlCode], { type: 'text/html;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      iframeRef.current.src = url
      return () => URL.revokeObjectURL(url)
    }
  }, [htmlCode])

  const handleDownload = () => {
    if (!htmlCode) return
    const blob = new Blob([htmlCode], { type: 'text/html;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'animation.html'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="preview-panel">
      <div className="preview-header">
        <h2>动画预览</h2>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {htmlCode && (
            <button onClick={handleDownload} style={{ padding: '6px 14px', borderRadius: 8, border: '1px solid #d1d5db', background: 'white', cursor: 'pointer', fontSize: 13 }}>
              下载 HTML
            </button>
          )}
        </div>
      </div>
      <div className="preview-content">
        {htmlCode ? (
          <iframe ref={iframeRef} className="preview-iframe" title="Animation Preview" sandbox="allow-scripts allow-same-origin" />
        ) : (
          <div className="preview-empty">
            <div>
              <div style={{ fontSize: 48, marginBottom: 16 }}>🎬</div>
              <div>输入需求后，生成的教学动画将在这里预览</div>
              <div style={{ fontSize: 13, marginTop: 8, color: '#94a3b8' }}>
                V3 架构：LLM 输出 JSON 场景描述，固定引擎渲染，零运行时错误
              </div>
            </div>
          </div>
        )}
      </div>

      {stepsLog.length > 0 && (
        <div className="steps-log">
          {stepsLog.map((step, i) => (
            <div key={i} className="step-entry">
              <span className="step-name">[{step.step}]</span>{' '}
              <span className="step-time">{step.duration_ms}ms</span>{' '}
              {step.output_preview && <span>- {step.output_preview.slice(0, 80)}</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
