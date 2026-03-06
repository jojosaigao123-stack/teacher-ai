import { useState } from 'react'
import Chat from './components/Chat'
import Preview from './components/Preview'
import AgentEditor from './components/AgentEditor'
import './App.css'

type Tab = 'chat' | 'editor'

function App() {
  const [activeTab, setActiveTab] = useState<Tab>('chat')
  const [htmlCode, setHtmlCode] = useState('')
  const [stepsLog, setStepsLog] = useState<any[]>([])

  return (
    <div className="app">
      <header className="app-header">
        <h1>Teacher AI</h1>
        <p className="subtitle">教学动画 Agent 系统</p>
        <nav className="tabs">
          <button
            className={activeTab === 'chat' ? 'active' : ''}
            onClick={() => setActiveTab('chat')}
          >
            对话生成
          </button>
          <button
            className={activeTab === 'editor' ? 'active' : ''}
            onClick={() => setActiveTab('editor')}
          >
            Agent 编排
          </button>
        </nav>
      </header>

      <main className="app-main">
        {activeTab === 'chat' ? (
          <div className="chat-layout">
            <Chat onResult={(html, log) => { setHtmlCode(html); setStepsLog(log) }} />
            <Preview htmlCode={htmlCode} stepsLog={stepsLog} />
          </div>
        ) : (
          <AgentEditor />
        )}
      </main>
    </div>
  )
}

export default App
