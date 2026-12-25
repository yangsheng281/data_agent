import {
  BulbOutlined,
  CheckOutlined,
  CloseOutlined,
  CloudUploadOutlined,
  CopyOutlined,
  DatabaseOutlined,
  DeleteOutlined,
  DownloadOutlined,
  DownOutlined,
  EditOutlined,
  FolderOpenOutlined,
  FullscreenOutlined,
  LockOutlined,
  LogoutOutlined,
  MessageOutlined,
  PlusOutlined,
  ReadOutlined,
  ReloadOutlined,
  RightOutlined,
  SaveOutlined,
  SendOutlined,
  SyncOutlined,
  UploadOutlined,
  UserOutlined,
} from '@ant-design/icons'
import {
  App as AntdApp,
  Avatar,
  Button,
  Card,
  Col,
  ConfigProvider,
  Divider,
  Empty,
  Form,
  Input,
  Layout,
  List,
  Menu,
  Modal,
  Progress,
  Result,
  Row,
  Segmented,
  Select,
  Skeleton,
  Space,
  Spin,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
  theme,
} from 'antd'
import type { UploadProps } from 'antd'
import dayjs from 'dayjs'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import {
  vscDarkPlus,
  vs,
} from 'react-syntax-highlighter/dist/esm/styles/prism'
import { format } from 'sql-formatter'
import SkillsPage from './SkillsPage'
import PermissionsPage from './PermissionsPage'
import {
  BrowserRouter,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom'

import {
  clearAuthSnapshot,
  createSession,
  extractSampleData,
  getMessages,
  getMetadataConfig,
  listMetadataConfigs,
  removeMetadataConfig,
  listSessions,
  login,
  matchSampleCsv,
  persistAuthSnapshot,
  previewMetadata,
  querySampleCsv,
  readAuthSnapshot,
  register,
  removeSession,
  saveMetadataConfig,
  updateMetadataConfig,
  exportTurnCsv,
  streamText2SQL,
  updateSession,
  uploadMetadataFile,
  type ConversationTurn,
  type MetadataConfig,
  type MetadataDraft,
  type SampleMatchResponse,
  type SampleMapping,
  type SampleQueryResponse,
  type SessionItem,
  type Text2SQLResponse,
} from './api'

const { Header, Content } = Layout

// 打开页面时不再展示内置示例；默认加载服务端已有的元数据配置
const emptyDraft: MetadataDraft = { tables: [], metrics: [] }

function ProtectedRoute() {
  const location = useLocation()
  const auth = readAuthSnapshot()

  if (!auth?.token) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }

  return <Outlet />
}

function AdminRoute() {
  const auth = readAuthSnapshot()
  if (auth?.role !== 'admin') {
    return <Navigate to="/chat" replace />
  }
  return <Outlet />
}

function LoginPage({
  onLoginSuccess,
}: {
  onLoginSuccess: () => void
}) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [submitting, setSubmitting] = useState(false)
  const navigate = useNavigate()
  const passwordRule = [
    { required: true, min: 8, message: '密码长度至少 8 位' },
    {
      pattern: /^(?=.*[A-Za-z])(?=.*\d).+$/,
      message: '密码需同时包含字母和数字',
    },
  ]

  const finishLogin = (payload: {
    access_token: string
    user_id: string
    user_name?: string | null
    role: string
  }) => {
    persistAuthSnapshot({
      token: payload.access_token,
      userId: payload.user_id,
      userName: payload.user_name,
      role: payload.role,
    })
    onLoginSuccess()
    navigate('/chat', { replace: true })
  }

  return (
    <div className="auth-page">
      <div className="auth-container">
        <div className="auth-header">
          <Typography.Title level={1} className="auth-title">
            NovaSQL
          </Typography.Title>
          <Typography.Text type="secondary" className="auth-subtitle">
            一站式智能会话分析平台，集成账号体系、对话式 SQL 生成与元数据可视化管理
          </Typography.Text>
        </div>

        <Card className="auth-card">
          <Segmented
            block
            value={mode}
            options={[
              { label: '登录', value: 'login' },
              { label: '注册', value: 'register' },
            ]}
            onChange={(value) => setMode(value as 'login' | 'register')}
            style={{ marginBottom: 24 }}
          />
          {mode === 'login' ? (
            <Form
              layout="vertical"
              onFinish={async (values) => {
                setSubmitting(true)
                try {
                  const response = await login(values)
                  finishLogin(response)
                } catch (error) {
                  message.error((error as Error).message)
                } finally {
                  setSubmitting(false)
                }
              }}
            >
              <Form.Item
                name="user_name"
                label="用户名"
                rules={[{ required: true, min: 2, message: '请输入用户名' }]}
              >
                <Input
                  prefix={<UserOutlined style={{ color: '#bfbfbf' }} />}
                  placeholder="请输入用户名"
                  size="large"
                />
              </Form.Item>
              <Form.Item name="password" label="密码" rules={passwordRule}>
                <Input.Password
                  prefix={<LockOutlined style={{ color: '#bfbfbf' }} />}
                  placeholder="请输入密码"
                  size="large"
                />
              </Form.Item>
              <Button
                type="primary"
                htmlType="submit"
                loading={submitting}
                block
                size="large"
                style={{ marginTop: 8 }}
              >
                安全登录
              </Button>
            </Form>
          ) : (
            <Form
              layout="vertical"
              onFinish={async (values) => {
                setSubmitting(true)
                try {
                  const response = await register(values)
                  finishLogin(response)
                } catch (error) {
                  message.error((error as Error).message)
                } finally {
                  setSubmitting(false)
                }
              }}
            >
              <Form.Item
                name="user_name"
                label="用户名"
                rules={[{ required: true, min: 2, message: '用户名至少 2 位' }]}
              >
                <Input
                  prefix={<UserOutlined style={{ color: '#bfbfbf' }} />}
                  placeholder="请输入用户名"
                  size="large"
                />
              </Form.Item>
              <Form.Item name="password" label="密码" rules={passwordRule}>
                <Input.Password
                  prefix={<LockOutlined style={{ color: '#bfbfbf' }} />}
                  placeholder="请输入密码"
                  size="large"
                />
              </Form.Item>
              <Form.Item
                name="confirm_password"
                label="确认密码"
                dependencies={['password']}
                rules={[
                  { required: true, message: '请再次输入密码' },
                  ({ getFieldValue }) => ({
                    validator(_, value) {
                      if (!value || getFieldValue('password') === value) {
                        return Promise.resolve()
                      }
                      return Promise.reject(
                        new Error('两次输入的密码不一致'),
                      )
                    },
                  }),
                ]}
              >
                <Input.Password
                  prefix={<LockOutlined style={{ color: '#bfbfbf' }} />}
                  placeholder="请再次输入密码"
                  size="large"
                />
              </Form.Item>
              <Button
                type="primary"
                htmlType="submit"
                loading={submitting}
                block
                size="large"
                style={{ marginTop: 8 }}
              >
                立即注册
              </Button>
            </Form>
          )}
        </Card>
      </div>
    </div>
  )
}

function ChatPage() {
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [currentThreadId, setCurrentThreadId] = useState('')
  const [messages, setMessages] = useState<ConversationTurn[]>([])
  const [inputValue, setInputValue] = useState('')
  const [exportPath, setExportPath] = useState(
    () => window.localStorage.getItem('novasql_export_path') || '',
  )
  // 默认不落盘：只有用户显式打开开关时才把结果写文件
  const [writeToFile, setWriteToFile] = useState(false)
  const [sampleModalOpen, setSampleModalOpen] = useState(false)
  const [sampleUploading, setSampleUploading] = useState(false)
  const [sampleRunning, setSampleRunning] = useState(false)
  const [sampleMatch, setSampleMatch] = useState<SampleMatchResponse | null>(null)
  const [sampleMapping, setSampleMapping] = useState<Record<string, string>>({})
  const [sampleResult, setSampleResult] = useState<SampleQueryResponse | null>(null)
  const [sampleUploadId, setSampleUploadId] = useState('')
  const [sampleFileName, setSampleFileName] = useState('')
  const [sampleHints, setSampleHints] = useState<SampleMapping[]>([])
  const [loadingSessions, setLoadingSessions] = useState(true)
  const [loadingMessages, setLoadingMessages] = useState(false)
  const [collapsedSqls, setCollapsedSqls] = useState<Record<string, boolean>>({})
  const [sending, setSending] = useState(false)
  const [errorText, setErrorText] = useState('')
  const [progressText, setProgressText] = useState('')
  const [editingThreadId, setEditingThreadId] = useState('')
  const [editingTitle, setEditingTitle] = useState('')
  const [renaming, setRenaming] = useState(false)

  const messageListRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = (behavior: ScrollBehavior = 'smooth') => {
    if (messageListRef.current) {
      const { scrollHeight, clientHeight } = messageListRef.current
      messageListRef.current.scrollTo({
        top: scrollHeight - clientHeight,
        behavior,
      })
    }
  }

  const currentDarkMode = document.documentElement.getAttribute('data-theme') === 'dark'

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const activeSession = useMemo(
    () => sessions.find((item) => item.thread_id === currentThreadId),
    [currentThreadId, sessions],
  )

  const loadSessions = async (shouldSelectLatest = false) => {
    setLoadingSessions(true)
    setErrorText('')
    try {
      const response = await listSessions()
      const items = response.items || []
      setSessions(items)
      
      if (shouldSelectLatest && items.length > 0) {
        setCurrentThreadId(items[0].thread_id)
      } else if (!currentThreadId && items[0]) {
        setCurrentThreadId(items[0].thread_id)
      }
    } catch (error) {
      const msg = (error as Error).message
      setErrorText(msg)
      message.error(`加载会话失败: ${msg}`)
    } finally {
      setLoadingSessions(false)
    }
  }

  const loadMessages = async (threadId: string) => {
    if (!threadId) return
    setLoadingMessages(true)
    setErrorText('')
    try {
      const response = await getMessages(threadId)
      setMessages([...(response.items || [])].reverse())
    } catch (error) {
      const msg = (error as Error).message
      setErrorText(msg)
      message.error(`加载消息失败: ${msg}`)
    } finally {
      setLoadingMessages(false)
    }
  }

  const handleCreateSession = async () => {
    try {
      const session = await createSession(`新会话 ${sessions.length + 1}`)
      setSessions((prev) => [session, ...prev])
      setCurrentThreadId(session.thread_id)
      setMessages([])
    } catch (error) {
      message.error((error as Error).message)
    }
  }

  const handleSend = async () => {
    const content = inputValue.trim()
    if (!content) {
      message.warning('请输入查询内容')
      return
    }
    let threadId = currentThreadId
    if (!threadId) {
      const session = await createSession(`新会话 ${sessions.length + 1}`)
      setSessions((prev) => [session, ...prev])
      setCurrentThreadId(session.thread_id)
      threadId = session.thread_id
    }
    setSending(true)
    setProgressText('开始分析中...')
    const trimmedExportPath = writeToFile ? exportPath.trim() : ''
    if (trimmedExportPath) {
      window.localStorage.setItem('novasql_export_path', trimmedExportPath)
    } else {
      window.localStorage.removeItem('novasql_export_path')
    }
    try {
      const draftTurn: ConversationTurn = {
        turn_number: messages.length + 1,
        user_message: content,
        assistant_message: '',
        resolved_query: '',
        generated_sql: null,
        sql_result: [],
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, draftTurn])
      setInputValue('')

      if (sampleUploadId) {
        const extracted = await extractSampleData({
          upload_id: sampleUploadId,
          requirement: content,
          thread_id: threadId,
          export_path: trimmedExportPath || undefined,
          hints: sampleHints,
        })
        setMessages((prev) => {
          const next = [...prev]
          const last = next[next.length - 1]
          if (!last) {
            return prev
          }
          next[next.length - 1] = {
            ...last,
            turn_number: extracted.turn_number ?? last.turn_number,
            assistant_message: extracted.answer,
            resolved_query: extracted.query,
            generated_sql: extracted.sql,
            sql_result: extracted.rows,
            need_clarification: Boolean(extracted.need_clarification),
            export_path: extracted.export_path || undefined,
          }
          return next
        })
        setProgressText('提取完成')
        void loadSessions()
        return
      }

      const response: Text2SQLResponse | null = await streamText2SQL(threadId, content, {
        exportPath: trimmedExportPath || undefined,
        onEvent: (event) => {
          if (event.type === 'progress') {
            const step = typeof event.step === 'string' ? event.step : '处理中'
            const statusText = typeof event.status === 'string' ? event.status : 'running'
            setProgressText(`${step} · ${statusText}`)
            return
          }

          if (event.type === 'assistant_delta') {
            const delta = typeof event.data === 'string' ? event.data : ''
            setMessages((prev) => {
              const next = [...prev]
              const last = next[next.length - 1]
              if (!last) return prev
              next[next.length - 1] = {
                ...last,
                assistant_message: `${last.assistant_message}${delta}`,
              }
              return next
            })
            return
          }

          if (event.type === 'final') {
            const finalData = event.data as Omit<Text2SQLResponse, 'cached'>
            setMessages((prev) => {
              const next = [...prev]
              const last = next[next.length - 1]
              if (!last) return prev
              next[next.length - 1] = {
                ...last,
                turn_number: finalData.turn_number,
                assistant_message: finalData.answer,
                resolved_query: finalData.query,
                generated_sql: finalData.sql,
                sql_result: finalData.sql_result,
                need_clarification: Boolean(finalData.need_clarification),
                export_path: finalData.export_path || undefined,
              }
              return next
            })
            setProgressText('分析完成')
            // 异步刷新会话列表，获取最新的 last_message_at
            void loadSessions()
          }
        },
      })

      if (response === null) {
        throw new Error('对话执行异常，请稍后重试')
      }
    } catch (error) {
      // 发生错误时，将最后一条草稿消息标记为错误状态或移除
      setMessages((prev) => {
        const next = [...prev]
        const last = next[next.length - 1]
        if (last && !last.assistant_message) {
          return next.slice(0, -1)
        }
        return next
      })
      message.error((error as Error).message)
    } finally {
      setProgressText('')
      setSending(false)
    }
  }

  const handleExportCsv = async (item: ConversationTurn) => {
    if (!currentThreadId) {
      message.warning('请先选择一个会话')
      return
    }
    if (!item.sql_result || item.sql_result.length === 0) {
      message.warning('当前轮次没有查询结果，暂无可导出数据')
      return
    }
    try {
      const result = await exportTurnCsv(currentThreadId, item.turn_number)
      const objectUrl = URL.createObjectURL(result.blob)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = result.fileName
      link.click()
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
      const hint = result.fallback ? '（配置目录不可写，已改用备用目录）' : ''
      message.success(`已导出 ${result.rowCount} 行，保存到 ${result.savedPath}${hint}`)
    } catch (error) {
      message.error((error as Error).message || '导出失败')
    }
  }

  const handleSampleFile = async (file: File) => {
    setSampleUploading(true)
    try {
      const result = await matchSampleCsv(file)
      setSampleMatch(result)
      setSampleResult(null)
      const initial: Record<string, string> = {}
      for (const match of result.matches) {
        const best = match.candidates[0]
        if (best) {
          initial[match.csv_column] = `${best.table_name}::${best.column_name}`
        }
      }
      setSampleMapping(initial)
      setSampleUploadId(result.upload_id)
      setSampleFileName(file.name)
      setSampleHints(
        result.matches
          .map((match) => {
            const best = match.candidates[0]
            if (!best) {
              return null
            }
            return {
              csv_column: match.csv_column,
              table_name: best.table_name,
              column_name: best.column_name,
            }
          })
          .filter((item): item is SampleMapping => item !== null),
      )
      setSampleModalOpen(true)
      if (result.matches.every((match) => match.candidates.length === 0)) {
        message.warning('CSV 的列没有匹配到任何元数据字段，请检查表头或先同步元数据')
      }
    } catch (error) {
      message.error((error as Error).message || '样本上传失败')
    } finally {
      setSampleUploading(false)
    }
  }

  const handleSampleRun = async () => {
    if (!sampleMatch) {
      return
    }
    const mappings = Object.entries(sampleMapping)
      .filter(([, value]) => Boolean(value))
      .map(([csvColumn, value]) => {
        const [tableName, columnName] = value.split('::')
        return { csv_column: csvColumn, table_name: tableName, column_name: columnName }
      })
    if (mappings.length === 0) {
      message.warning('请至少为一个 CSV 列选择匹配字段')
      return
    }
    if (new Set(mappings.map((item) => item.table_name)).size > 1) {
      message.warning('一次只能匹配同一张表，请把各列选到同一张表')
      return
    }
    setSampleRunning(true)
    try {
      const result = await querySampleCsv({
        upload_id: sampleMatch.upload_id,
        mappings,
        export_path: exportPath.trim() || undefined,
        limit: 500,
      })
      setSampleResult(result)
      if (result.export_path) {
        message.success(`匹配 ${result.row_count} 行，已写入 ${result.export_path}`)
      } else {
        message.success(`匹配 ${result.row_count} 行`)
      }
    } catch (error) {
      message.error((error as Error).message || '匹配查询失败')
    } finally {
      setSampleRunning(false)
    }
  }

  const handleRename = async (threadId: string) => {
    const title = editingTitle.trim()
    if (!title) {
      message.warning('会话标题不能为空')
      return
    }
    if (title.length > 50) {
      message.warning('会话标题过长（建议 50 字以内）')
      return
    }

    setRenaming(true)
    try {
      await updateSession(threadId, { session_title: title })
      message.success('重命名成功')
      setEditingThreadId('')
      void loadSessions()
    } catch (error) {
      message.error((error as Error).message || '重命名失败，请稍后重试')
    } finally {
      setRenaming(false)
    }
  }

  useEffect(() => {
    void loadSessions(true)
  }, [])

  useEffect(() => {
    if (currentThreadId) {
      void loadMessages(currentThreadId)
    }
  }, [currentThreadId])

  return (
    <div className="chat-page">
      <Card className="sidebar-card">
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <Space style={{ width: '100%', justifyContent: 'space-between' }}>
            <Typography.Title level={4} style={{ margin: 0 }}>
              会话列表
            </Typography.Title>
            <Space>
              <Button icon={<ReloadOutlined />} onClick={() => void loadSessions()} />
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => void handleCreateSession()}
              >
                新建会话
              </Button>
            </Space>
          </Space>
          {loadingSessions ? <Skeleton active paragraph={{ rows: 4 }} /> : null}
          {!loadingSessions && sessions.length === 0 ? (
            <Empty description="暂无会话，点击新建开始分析" />
          ) : null}
          <List
            dataSource={sessions}
            renderItem={(item) => (
              <List.Item
                className={
                  item.thread_id === currentThreadId
                    ? 'session-item active'
                    : 'session-item'
                }
                actions={
                  item.thread_id === editingThreadId
                    ? [
                        <Button
                          key="save"
                          type="text"
                          icon={<CheckOutlined />}
                          loading={renaming}
                          onClick={() => void handleRename(item.thread_id)}
                        />,
                        <Button
                          key="cancel"
                          type="text"
                          icon={<CloseOutlined />}
                          onClick={() => setEditingThreadId('')}
                        />,
                      ]
                    : [
                        <Button
                          key="edit"
                          type="text"
                          icon={<EditOutlined />}
                          onClick={(e) => {
                            e.stopPropagation()
                            setEditingThreadId(item.thread_id)
                            setEditingTitle(item.session_title || '')
                          }}
                        />,
                        <Button
                          key="delete"
                          danger
                          type="text"
                          icon={<DeleteOutlined />}
                          onClick={async (e) => {
                            e.stopPropagation()
                            await removeSession(item.thread_id)
                            if (item.thread_id === currentThreadId) {
                              setCurrentThreadId('')
                              setMessages([])
                            }
                            void loadSessions()
                          }}
                        />,
                      ]
                }
                onClick={() => {
                  if (editingThreadId !== item.thread_id) {
                    setCurrentThreadId(item.thread_id)
                  }
                }}
              >
                <List.Item.Meta
                  title={
                    item.thread_id === editingThreadId ? (
                      <Input
                        size="small"
                        value={editingTitle}
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onPressEnter={() => void handleRename(item.thread_id)}
                        autoFocus
                        onClick={(e) => e.stopPropagation()}
                      />
                    ) : (
                      item.session_title || '未命名会话'
                    )
                  }
                  description={
                    item.last_message_at
                      ? dayjs(item.last_message_at).format('YYYY-MM-DD HH:mm')
                      : '暂无聊天记录'
                  }
                />
              </List.Item>
            )}
          />
        </Space>
      </Card>

      <Card className="chat-card">
        <div className="chat-header" style={{ marginBottom: 24 }}>
          <div>
            <Typography.Title level={4} style={{ margin: 0 }}>
              {activeSession?.session_title || '数据提取会话'}
            </Typography.Title>
            <Typography.Text type="secondary">
              描述提数需求 → 自动生成 SQL → 按指定路径写入 CSV
            </Typography.Text>
          </div>
          {activeSession ? <Tag color="blue">{activeSession.thread_id}</Tag> : null}
        </div>

        {errorText ? (
          <Result status="warning" title="接口请求异常" subTitle={errorText} />
        ) : null}
        {loadingMessages ? (
          <div style={{ padding: 40, textAlign: 'center' }}>
            <Spin tip="加载聊天记录中..." />
          </div>
        ) : null}
        {!loadingMessages && messages.length === 0 ? (
          <Empty
            style={{ margin: 'auto' }}
            description="暂无聊天记录，输入自然语言开始对话"
          />
        ) : null}

        <div className="message-list" ref={messageListRef}>
          {messages.map((item) => (
            <div key={`${item.turn_number}-${item.created_at}`} className="message-row">
              <div className="message-bubble user">
                <Typography.Paragraph>{item.user_message}</Typography.Paragraph>
              </div>

              {item.assistant_message || item.generated_sql ? (
                <div className="message-bubble assistant">
                  {item.need_clarification ? (
                    <Tag color="gold" style={{ marginBottom: 8 }}>
                      需要补充信息
                    </Tag>
                  ) : null}
                  <Typography.Paragraph>{item.assistant_message}</Typography.Paragraph>
                  {item.export_path ? (
                    <div className="secondary-info">已自动保存：{item.export_path}</div>
                  ) : null}
                  {item.resolved_query &&
                  item.resolved_query.trim() !== item.user_message.trim() && (
                    <div className="secondary-info">
                      改写查询：{item.resolved_query}
                    </div>
                  )}

                  {item.generated_sql && (
                    <div className="sql-container">
                      <div
                        className="sql-header"
                        style={{ cursor: 'pointer' }}
                        onClick={() => {
                          const key = `${currentThreadId}-${item.turn_number}`
                          setCollapsedSqls((prev) => ({
                            ...prev,
                            [key]: !prev[key],
                          }))
                        }}
                      >
                        <Space>
                          {collapsedSqls[`${currentThreadId}-${item.turn_number}`] ===
                          true ? (
                            <DownOutlined />
                          ) : (
                            <RightOutlined />
                          )}
                          <DatabaseOutlined />
                          <span>SQL 语句</span>
                        </Space>
                        <Space>
                          <Button
                            type="text"
                            size="small"
                            icon={<CopyOutlined />}
                            onClick={(e) => {
                              e.stopPropagation()
                              void navigator.clipboard.writeText(item.generated_sql!)
                              message.success('SQL 已复制到剪贴板')
                            }}
                          >
                            复制
                          </Button>
                        </Space>
                      </div>
                      {collapsedSqls[`${currentThreadId}-${item.turn_number}`] ===
                        true && (
                        <div className="sql-content">
                          <SyntaxHighlighter
                            language="sql"
                            style={currentDarkMode ? vscDarkPlus : vs}
                            customStyle={{ margin: 0, padding: '16px' }}
                            className="sql-highlight-container"
                          >
                            {format(item.generated_sql, {
                              language: 'mysql',
                            })}
                          </SyntaxHighlighter>
                        </div>
                      )}

                      <div className="result-table-container">
                        <div
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            marginBottom: 12,
                            fontSize: 12,
                            color: '#64748b',
                            fontWeight: 600,
                          }}
                        >
                          <span>查询结果 ({item.sql_result?.length || 0} 行)</span>
                          <Button
                            type="text"
                            size="small"
                            icon={<DownloadOutlined />}
                            style={{ fontWeight: 400 }}
                            onClick={() => void handleExportCsv(item)}
                          >
                            导出 CSV
                          </Button>
                        </div>
                        <Table
                          className="custom-result-table"
                          rowKey={(_, index) => `${item.turn_number}-${index}`}
                          dataSource={item.sql_result || []}
                          size="small"
                          pagination={
                            item.sql_result && item.sql_result.length > 5
                              ? { pageSize: 5, size: 'small' }
                              : false
                          }
                          scroll={{ x: 'max-content' }}
                          columns={Object.keys(item.sql_result?.[0] || {}).map(
                            (key) => ({
                              title: key,
                              dataIndex: key,
                              key,
                              render: (val) => (
                                <span style={{ fontFamily: 'monospace' }}>
                                  {String(val)}
                                </span>
                              ),
                            }),
                          )}
                          locale={{ emptyText: '暂无查询数据' }}
                        />
                      </div>
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          ))}
          {sending && progressText && (
            <div className="message-row">
              <div className="message-bubble assistant thinking-bubble">
                <Space>
                  <Spin size="small" />
                  <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                    {progressText}
                  </Typography.Text>
                </Space>
              </div>
            </div>
          )}
        </div>

        <div className="chat-input-area">
          {sampleUploadId ? (
            <div style={{ marginBottom: 8 }}>
              <Tag
                color="purple"
                closable
                onClose={() => {
                  setSampleUploadId('')
                  setSampleFileName('')
                  setSampleHints([])
                }}
              >
                已加载样本：{sampleFileName || sampleUploadId.slice(0, 8)}
                （在下方描述关联/加工需求）
              </Tag>
            </div>
          ) : null}
          <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
            <Switch
              checked={writeToFile}
              onChange={setWriteToFile}
              checkedChildren="写入文件"
              unCheckedChildren="仅展示"
            />
            <Input
              allowClear
              disabled={!writeToFile}
              prefix={<FolderOpenOutlined style={{ color: '#bfbfbf' }} />}
              placeholder="打开左侧开关后填写：E:\\提数\\a69明细.csv 或 E:\\提数 目录"
              value={exportPath}
              onChange={(event) => setExportPath(event.target.value)}
              style={{ flex: 1 }}
            />
            <Upload
              accept=".csv,text/csv"
              showUploadList={false}
              beforeUpload={(file) => {
                void handleSampleFile(file as File)
                return false
              }}
            >
              <Button icon={<UploadOutlined />} loading={sampleUploading}>
                上传样本 CSV
              </Button>
            </Upload>
          </div>
          <Input.TextArea
            rows={3}
            value={inputValue}
            onChange={(event) => setInputValue(event.target.value)}
            placeholder="描述提数需求：涉及的表、口径、字段拆分、关联条件与筛选条件，例如：把 A69 的 score 拆成个/十/百位，按 cell 关联流水样本，结果写 CSV"
            onPressEnter={(e) => {
              if (!e.shiftKey) {
                e.preventDefault()
                void handleSend()
              }
            }}
          />
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 }}>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              支持 Shift + Enter 换行
            </Typography.Text>
            <Button
              type="primary"
              icon={<SendOutlined />}
              loading={sending}
              onClick={() => void handleSend()}
              size="large"
              shape="round"
            >
              开始提取
            </Button>
          </div>
        </div>

        <Modal
          title="样本匹配提数"
          open={sampleModalOpen}
          width={1080}
          onCancel={() => setSampleModalOpen(false)}
          footer={[
            <Button key="close" onClick={() => setSampleModalOpen(false)}>
              关闭
            </Button>,
            <Button
              key="run"
              loading={sampleRunning}
              onClick={() => void handleSampleRun()}
            >
              按样本值查询
            </Button>,
            <Button
              key="extract"
              type="primary"
              onClick={() => {
                setSampleModalOpen(false)
                message.info(
                  '样本已加载，请在输入框描述关联方式，例如：用样本中的 swift_number 关联 apicode_224_20261123_result_01 的 swift_number，提取关联后的数据',
                )
              }}
            >
              使用该样本提数
            </Button>,
          ]}
        >
          {sampleMatch ? (
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              <Typography.Text type="secondary">
                样本共 {sampleMatch.row_count} 行 / {sampleMatch.columns.length} 列
                {sampleMatch.truncated ? '（超过 5000 行，仅读取前 5000 行）' : ''}
                ；导出路径：{exportPath.trim() || '未填（仅在弹窗展示）'}
              </Typography.Text>
              <Typography.Text type="secondary">
                点“使用该样本提数”后，样本会建成数仓表，并在输入框用自然语言描述如何关联/加工（可用“按样本值查询”先做单表过滤）。
              </Typography.Text>

              <Table
                size="small"
                pagination={false}
                rowKey={(item) => item.csv_column}
                dataSource={sampleMatch.matches}
                columns={[
                  { title: 'CSV 列', dataIndex: 'csv_column', width: 180 },
                  {
                    title: '匹配表字段',
                    width: 380,
                    render: (_value, item) => (
                      <Select
                        style={{ width: '100%' }}
                        allowClear
                        placeholder="未匹配到字段"
                        value={sampleMapping[item.csv_column]}
                        onChange={(value) =>
                          setSampleMapping((prev) => ({
                            ...prev,
                            [item.csv_column]: value || '',
                          }))
                        }
                        options={item.candidates.map((candidate) => ({
                          value: `${candidate.table_name}::${candidate.column_name}`,
                          label: `${candidate.table_name}.${candidate.column_name}`,
                        }))}
                      />
                    ),
                  },
                  {
                    title: '置信度',
                    width: 90,
                    render: (_value, item) => {
                      const selected = sampleMapping[item.csv_column]
                      const candidate = item.candidates.find(
                        (option) => `${option.table_name}::${option.column_name}` === selected,
                      )
                      return candidate ? `${Math.round(candidate.confidence * 100)}%` : '-'
                    },
                  },
                  {
                    title: '依据',
                    render: (_value, item) => {
                      const selected = sampleMapping[item.csv_column]
                      const candidate = item.candidates.find(
                        (option) => `${option.table_name}::${option.column_name}` === selected,
                      )
                      return candidate ? candidate.reason : '-'
                    },
                  },
                ]}
              />

              <div>
                <Typography.Text strong>样本预览</Typography.Text>
                <Table
                  size="small"
                  pagination={false}
                  dataSource={sampleMatch.preview_rows}
                  rowKey={(_row, index) => `preview-${index}`}
                  columns={sampleMatch.columns.map((column) => ({
                    title: column,
                    dataIndex: column,
                    render: (value: unknown) => String(value ?? ''),
                  }))}
                  scroll={{ x: 'max-content' }}
                />
              </div>

              {sampleResult ? (
                <div>
                  <Typography.Text strong>
                    匹配结果（{sampleResult.row_count} 行，表 {sampleResult.matched_table}）
                  </Typography.Text>
                  {sampleResult.export_path ? (
                    <div className="secondary-info">已写入：{sampleResult.export_path}</div>
                  ) : null}
                  <pre
                    style={{
                      margin: '8px 0',
                      padding: 12,
                      background: '#f6f8fa',
                      borderRadius: 6,
                      whiteSpace: 'pre-wrap',
                      fontSize: 12,
                    }}
                  >
                    {sampleResult.sql}
                  </pre>
                  <Table
                    size="small"
                    dataSource={sampleResult.rows}
                    rowKey={(_row, index) => `result-${index}`}
                    pagination={{ pageSize: 10, size: 'small' }}
                    scroll={{ x: 'max-content' }}
                    columns={Object.keys(sampleResult.rows[0] || {}).map((key) => ({
                      title: key,
                      dataIndex: key,
                      render: (value: unknown) => String(value ?? ''),
                    }))}
                  />
                </div>
              ) : null}
            </Space>
          ) : null}
        </Modal>
      </Card>
    </div>
  )
}

function MetadataPage() {
  const [draft, setDraft] = useState<MetadataDraft>(emptyDraft)
  const [yamlPreview, setYamlPreview] = useState('')
  const [configs, setConfigs] = useState<MetadataConfig[]>([])
  const [configName, setConfigName] = useState('')
  const [description, setDescription] = useState('')
  const [selectedConfigId, setSelectedConfigId] = useState<number | null>(null)
  const [loadingConfig, setLoadingConfig] = useState(false)
  const [saving, setSaving] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [activeTableIndex, setActiveTableIndex] = useState(0)
  const [activeMetricIndex, setActiveMetricIndex] = useState(0)
  const [yamlModalVisible, setYamlModalVisible] = useState(false)

  // 同步状态监控
  const [syncModalVisible, setSyncModalVisible] = useState(false)
  const [syncProgress, setSyncProgress] = useState(0)
  const [syncLogs, setSyncLogs] = useState<string[]>([])
  const logEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [syncLogs])

  const currentTable = draft.tables[activeTableIndex]
  const currentMetric = draft.metrics[activeMetricIndex]

  const addTable = () => {
    setDraft((prev) => ({
      ...prev,
      tables: [
        ...prev.tables,
        {
          name: `new_table_${prev.tables.length + 1}`,
          role: 'dim',
          description: '',
          columns: [],
        },
      ],
    }))
    setActiveTableIndex(draft.tables.length)
  }

  const removeTable = (index: number) => {
    if (draft.tables.length <= 1) {
      message.warning('至少需要保留一张表')
      return
    }
    setDraft((prev) => ({
      ...prev,
      tables: prev.tables.filter((_, i) => i !== index),
    }))
    if (activeTableIndex >= index && activeTableIndex > 0) {
      setActiveTableIndex(activeTableIndex - 1)
    }
  }

  const addMetric = () => {
    setDraft((prev) => ({
      ...prev,
      metrics: [
        ...prev.metrics,
        {
          name: `new_metric_${prev.metrics.length + 1}`,
          description: '',
          relevant_columns: [],
          alias: [],
          sql_examples: [],
        },
      ],
    }))
    setActiveMetricIndex(draft.metrics.length)
  }

  const removeMetric = (index: number) => {
    if (draft.metrics.length <= 1) {
      message.warning('至少需要保留一个指标')
      return
    }
    setDraft((prev) => ({
      ...prev,
      metrics: prev.metrics.filter((_, i) => i !== index),
    }))
    if (activeMetricIndex >= index && activeMetricIndex > 0) {
      setActiveMetricIndex(activeMetricIndex - 1)
    }
  }

  const addColumn = () => {
    setDraft((prev) => {
      const next = { ...prev }
      const tables = [...next.tables]
      const table = { ...tables[activeTableIndex] }
      table.columns = [
        ...table.columns,
        {
          name: `new_column_${table.columns.length + 1}`,
          role: 'dimension',
          description: '',
          alias: [],
          sync: false,
        },
      ]
      tables[activeTableIndex] = table
      next.tables = tables
      return next
    })
  }

  const removeColumn = (index: number) => {
    setDraft((prev) => {
      const next = { ...prev }
      const tables = [...next.tables]
      const table = { ...tables[activeTableIndex] }
      table.columns = table.columns.filter((_, i) => i !== index)
      tables[activeTableIndex] = table
      next.tables = tables
      return next
    })
  }

  const updateColumn = (index: number, key: string, value: any) => {
    setDraft((prev) => {
      const next = { ...prev }
      const tables = [...next.tables]
      const table = { ...tables[activeTableIndex] }
      const columns = [...table.columns]
      columns[index] = { ...columns[index], [key]: value }
      table.columns = columns
      tables[activeTableIndex] = table
      next.tables = tables
      return next
    })
  }

  const loadConfigs = async () => {
    try {
      const response = await listMetadataConfigs()
      setConfigs(response.items || [])
    } catch (error) {
      message.error(`加载配置列表失败: ${(error as Error).message}`)
    }
  }

  const handleSelectConfig = async (id: number, silent = false) => {
    setLoadingConfig(true)
    try {
      const config = await getMetadataConfig(id)
      setSelectedConfigId(config.id)
      setConfigName(config.config_name)
      setDescription(config.description || '')
      setDraft(config.draft)
      setYamlPreview(config.content)
      if (!silent) {
        message.success(`已加载配置: ${config.config_name}`)
      }
    } catch (error) {
      message.error(`加载配置失败: ${(error as Error).message}`)
    } finally {
      setLoadingConfig(false)
    }
  }

  const handlePreview = async (currentDraft: MetadataDraft) => {
    try {
      const response = await previewMetadata(configName, description, currentDraft)
      setYamlPreview(response.yaml_content)
    } catch (error) {
      message.error((error as Error).message)
    }
  }

  useEffect(() => {
    // 优先加载服务端已保存的元数据配置；没有配置时才显示空白草稿
    const bootstrap = async () => {
      try {
        const response = await listMetadataConfigs()
        const items = response.items || []
        setConfigs(items)
        if (items.length > 0) {
          await handleSelectConfig(items[0].id, true)
          return
        }
      } catch (error) {
        message.error(`加载配置列表失败: ${(error as Error).message}`)
      }
      setYamlPreview('')
    }
    void bootstrap()
  }, [])

  const uploadProps: UploadProps = useMemo(() => ({
    showUploadList: false,
    customRequest: async ({ file, onSuccess, onError }) => {
      try {
        const response = await uploadMetadataFile(file as File)
        setDraft(response.draft)
        setYamlPreview(response.yaml_content)
        message.success(`已解析文件 ${response.file_name}`)
        onSuccess?.(response)
      } catch (error) {
        message.error(`文件解析失败: ${(error as Error).message}`)
        onError?.(error as Error)
      }
    },
  }), [])

  return (
    <div className="metadata-page">
      <div
        style={{
          marginBottom: 24,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
        }}
      >
        <div>
          <Typography.Title level={3} style={{ margin: 0 }}>
            元数据管理
          </Typography.Title>
          <Typography.Text type="secondary">
            可视化配置数仓表结构与业务指标，实时同步至 RAG 知识库
          </Typography.Text>
        </div>
        <Space>
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => {
              setSelectedConfigId(null)
              setConfigName('')
              setDescription('')
              setDraft(emptyDraft)
              setYamlPreview('')
              setActiveTableIndex(0)
              setActiveMetricIndex(0)
            }}
          >
            新建配置
          </Button>
        </Space>
      </div>

      <div className="metadata-content">
        <Card className="config-form-card" styles={{ body: { padding: 0 } }}>
          <Spin spinning={loadingConfig}>
            <div className="ant-card-body">
              <Form layout="vertical">
                <Row gutter={24}>
                  <Col span={8}>
                    <Form.Item label="配置名称" required>
                      <Input
                        placeholder="给这份元数据起个名字"
                        value={configName}
                        onChange={(e) => setConfigName(e.target.value)}
                      />
                    </Form.Item>
                  </Col>
                  <Col span={16}>
                    <Form.Item label="配置备注/描述">
                      <Input
                        placeholder="记录这份配置的用途或变更点"
                        value={description}
                        onChange={(e) => setDescription(e.target.value)}
                      />
                    </Form.Item>
                  </Col>
                </Row>
              </Form>

              <Divider style={{ margin: '0 0 24px 0' }} />

              <Tabs
                className="metadata-tabs"
                items={[
                  {
                    key: 'tables',
                    label: (
                      <span>
                        <DatabaseOutlined /> 数据表管理
                      </span>
                    ),
                    children: (
                      <div style={{ display: 'flex', gap: 24, minHeight: 500 }}>
                        <div style={{ width: 200, borderRight: '1px solid rgba(0,0,0,0.06)', paddingRight: 16 }}>
                          <Button
                            type="dashed"
                            block
                            icon={<PlusOutlined />}
                            onClick={addTable}
                            style={{ marginBottom: 16 }}
                          >
                            添加表
                          </Button>
                          <Menu
                            mode="inline"
                            selectedKeys={[activeTableIndex.toString()]}
                            onClick={({ key }) => setActiveTableIndex(parseInt(key))}
                            style={{ borderRight: 'none' }}
                            items={draft.tables.map((table, index) => ({
                              key: index.toString(),
                              label: (
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{table.name || `未命名表 ${index + 1}`}</span>
                                  {draft.tables.length > 1 && (
                                    <DeleteOutlined 
                                      className="delete-icon-hover"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        removeTable(index);
                                      }}
                                    />
                                  )}
                                </div>
                              )
                            }))}
                          />
                        </div>
                        <div style={{ flex: 1 }}>
                          {currentTable ? (
                            <Form layout="vertical">
                              <Row gutter={24}>
                                <Col span={8}>
                                  <Form.Item label="物理表名">
                                    <Input
                                      value={currentTable.name}
                                      onChange={(event) =>
                                        setDraft((prev) => {
                                          const next = { ...prev }
                                          next.tables[activeTableIndex] = {
                                            ...next.tables[activeTableIndex],
                                            name: event.target.value,
                                          }
                                          return next
                                        })
                                      }
                                    />
                                  </Form.Item>
                                </Col>
                                <Col span={8}>
                                  <Form.Item label="表角色">
                                    <Select
                                      value={currentTable.role}
                                      options={[
                                        { value: 'fact', label: '事实表' },
                                        { value: 'dim', label: '维度表' },
                                      ]}
                                      onChange={(value) =>
                                        setDraft((prev) => {
                                          const next = { ...prev }
                                          next.tables[activeTableIndex] = {
                                            ...next.tables[activeTableIndex],
                                            role: value,
                                          }
                                          return next
                                        })
                                      }
                                    />
                                  </Form.Item>
                                </Col>
                                <Col span={8}>
                                  <Form.Item label="业务描述">
                                    <Input
                                      value={currentTable.description}
                                      onChange={(event) =>
                                        setDraft((prev) => {
                                          const next = { ...prev }
                                          next.tables[activeTableIndex] = {
                                            ...next.tables[activeTableIndex],
                                            description: event.target.value,
                                          }
                                          return next
                                        })
                                      }
                                    />
                                  </Form.Item>
                                </Col>
                              </Row>
                              <Divider style={{ margin: '16px 0' }}>字段定义</Divider>
                              <Table
                                className="column-table"
                                dataSource={currentTable.columns || []}
                                rowKey={(record, index) => `${record.name}-${index}`}
                                pagination={false}
                                size="small"
                                columns={[
                                  {
                                    title: '字段名',
                                    dataIndex: 'name',
                                    width: 140,
                                    render: (val, _, index) => (
                                      <Input
                                        size="small"
                                        value={val}
                                        onChange={(e) => updateColumn(index, 'name', e.target.value)}
                                      />
                                    ),
                                  },
                                  {
                                    title: '角色',
                                    dataIndex: 'role',
                                    width: 110,
                                    render: (val, _, index) => (
                                      <Select
                                        size="small"
                                        value={val}
                                        style={{ width: '100%' }}
                                        options={[
                                          { value: 'measure', label: '指标' },
                                          { value: 'dimension', label: '维度' },
                                          { value: 'primary_key', label: '主键' },
                                          { value: 'foreign_key', label: '外键' },
                                        ]}
                                        onChange={(v) => updateColumn(index, 'role', v)}
                                      />
                                    ),
                                  },
                                  {
                                    title: '业务描述',
                                    dataIndex: 'description',
                                    render: (val, _, index) => (
                                      <Input
                                        size="small"
                                        value={val}
                                        onChange={(e) =>
                                          updateColumn(index, 'description', e.target.value)
                                        }
                                      />
                                    ),
                                  },
                                  {
                                    title: '同义别名',
                                    dataIndex: 'alias',
                                    width: 160,
                                    render: (val, _, index) => (
                                      <Select
                                        mode="tags"
                                        size="small"
                                        style={{ width: '100%' }}
                                        value={val}
                                        onChange={(v) => updateColumn(index, 'alias', v)}
                                        placeholder="回车添加"
                                      />
                                    ),
                                  },
                                  {
                                    title: '同步',
                                    dataIndex: 'sync',
                                    width: 60,
                                    align: 'center',
                                    render: (val, _, index) => (
                                      <Switch
                                        size="small"
                                        checked={val}
                                        onChange={(v) => updateColumn(index, 'sync', v)}
                                      />
                                    ),
                                  },
                                  {
                                    title: '',
                                    width: 40,
                                    align: 'center',
                                    render: (_, __, index) => (
                                      <Button
                                        type="text"
                                        danger
                                        size="small"
                                        icon={<DeleteOutlined />}
                                        onClick={() => removeColumn(index)}
                                      />
                                    ),
                                  },
                                ]}
                              />
                              <Button
                                type="dashed"
                                block
                                icon={<PlusOutlined />}
                                onClick={addColumn}
                                style={{ marginTop: 16, borderRadius: 8 }}
                              >
                                添加字段
                              </Button>
                            </Form>
                          ) : (
                            <Empty description="请选择或添加一个数据表" />
                          )}
                        </div>
                      </div>
                    ),
                  },
                  {
                    key: 'metrics',
                    label: (
                      <span>
                        <SyncOutlined /> 指标管理
                      </span>
                    ),
                    children: (
                      <div style={{ display: 'flex', gap: 24, minHeight: 500 }}>
                        <div style={{ width: 200, borderRight: '1px solid rgba(0,0,0,0.06)', paddingRight: 16 }}>
                          <Button
                            type="dashed"
                            block
                            icon={<PlusOutlined />}
                            onClick={addMetric}
                            style={{ marginBottom: 16 }}
                          >
                            添加指标
                          </Button>
                          <Menu
                            mode="inline"
                            selectedKeys={[activeMetricIndex.toString()]}
                            onClick={({ key }) => setActiveMetricIndex(parseInt(key))}
                            style={{ borderRight: 'none' }}
                            items={draft.metrics.map((metric, index) => ({
                              key: index.toString(),
                              label: (
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{metric.name || `新指标 ${index + 1}`}</span>
                                  {draft.metrics.length > 1 && (
                                    <DeleteOutlined 
                                      className="delete-icon-hover"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        removeMetric(index);
                                      }}
                                    />
                                  )}
                                </div>
                              )
                            }))}
                          />
                        </div>
                        <div style={{ flex: 1 }}>
                          {currentMetric ? (
                            <Form layout="vertical">
                              <Row gutter={24}>
                                <Col span={8}>
                                  <Form.Item label="指标标准名">
                                    <Input
                                      value={currentMetric.name}
                                      onChange={(event) =>
                                        setDraft((prev) => {
                                          const next = { ...prev }
                                          next.metrics[activeMetricIndex] = {
                                            ...next.metrics[activeMetricIndex],
                                            name: event.target.value,
                                          }
                                          return next
                                        })
                                      }
                                    />
                                  </Form.Item>
                                </Col>
                                <Col span={16}>
                                  <Form.Item label="指标口径描述">
                                    <Input
                                      value={currentMetric.description}
                                      onChange={(event) =>
                                        setDraft((prev) => {
                                          const next = { ...prev }
                                          next.metrics[activeMetricIndex] = {
                                            ...next.metrics[activeMetricIndex],
                                            description: event.target.value,
                                          }
                                          return next
                                        })
                                      }
                                    />
                                  </Form.Item>
                                </Col>
                              </Row>
                              <Form.Item label="同义别名">
                                <Select
                                  mode="tags"
                                  value={currentMetric.alias}
                                  onChange={(value) =>
                                    setDraft((prev) => {
                                      const next = { ...prev }
                                      next.metrics[activeMetricIndex] = {
                                        ...next.metrics[activeMetricIndex],
                                        alias: value,
                                      }
                                      return next
                                    })
                                  }
                                />
                              </Form.Item>
                              <Form.Item label="关联物理字段">
                                <Select
                                  mode="tags"
                                  value={currentMetric.relevant_columns}
                                  onChange={(value) =>
                                    setDraft((prev) => {
                                      const next = { ...prev }
                                      next.metrics[activeMetricIndex] = {
                                        ...next.metrics[activeMetricIndex],
                                        relevant_columns: value,
                                      }
                                      return next
                                    })
                                  }
                                />
                              </Form.Item>
                              <Form.Item label="SQL 示例">
                                <Space direction="vertical" style={{ width: '100%' }}>
                                  {(currentMetric.sql_examples || []).map((sql, index) => (
                                    <div key={index} style={{ display: 'flex', gap: 12, alignItems: 'flex-start' }}>
                                      <Input.TextArea
                                        autoSize={{ minRows: 2, maxRows: 6 }}
                                        value={sql}
                                        onChange={(event) => {
                                          const nextSqls = [...currentMetric.sql_examples]
                                          nextSqls[index] = event.target.value
                                          setDraft((prev) => {
                                            const next = { ...prev }
                                            next.metrics[activeMetricIndex] = {
                                              ...next.metrics[activeMetricIndex],
                                              sql_examples: nextSqls,
                                            }
                                            return next
                                          })
                                        }}
                                        style={{ flex: 1, fontFamily: 'monospace' }}
                                      />
                                      <Button
                                        type="text"
                                        danger
                                        icon={<DeleteOutlined />}
                                        onClick={() => {
                                          const nextSqls = currentMetric.sql_examples.filter((_, i) => i !== index)
                                          setDraft((prev) => {
                                            const next = { ...prev }
                                            next.metrics[activeMetricIndex] = {
                                              ...next.metrics[activeMetricIndex],
                                              sql_examples: nextSqls,
                                            }
                                            return next
                                          })
                                        }}
                                      />
                                    </div>
                                  ))}
                                  <Button
                                    type="dashed"
                                    block
                                    icon={<PlusOutlined />}
                                    onClick={() => {
                                      setDraft((prev) => {
                                        const next = { ...prev }
                                        next.metrics[activeMetricIndex] = {
                                          ...next.metrics[activeMetricIndex],
                                          sql_examples: [...(next.metrics[activeMetricIndex].sql_examples || []), ''],
                                        }
                                        return next
                                      })
                                    }}
                                  >
                                    添加 SQL 示例
                                  </Button>
                                </Space>
                              </Form.Item>
                            </Form>
                          ) : (
                            <Empty description="请选择或添加一个指标" />
                          )}
                        </div>
                      </div>
                    ),
                  },
                ]}
              />
          </div>
          </Spin>
          <div className="action-bar">
            <Button
              icon={<ReloadOutlined />}
              onClick={() => void handlePreview(draft)}
            >
              更新预览
            </Button>
            <Upload {...uploadProps}>
              <Button icon={<CloudUploadOutlined />}>导入 YAML</Button>
            </Upload>
            <Button
              type="primary"
              icon={<SaveOutlined />}
              loading={saving}
              onClick={async () => {
                if (!configName) {
                  message.warning('请输入配置名称')
                  return
                }
                setSaving(true)
                try {
                  let saved: MetadataConfig
                  if (selectedConfigId) {
                    saved = await updateMetadataConfig(
                      selectedConfigId,
                      configName,
                      description,
                      draft,
                    )
                    message.success('配置已更新')
                  } else {
                    saved = await saveMetadataConfig(
                      configName,
                      description,
                      draft,
                    )
                    message.success('配置已保存')
                  }
                  setSelectedConfigId(saved.id)
                  await loadConfigs()
                } catch (error) {
                  message.error((error as Error).message)
                } finally {
                  setSaving(false)
                }
              }}
            >
              保存配置
            </Button>
            <Button
              type="primary"
              ghost
              icon={<SyncOutlined />}
              loading={syncing}
              disabled={!selectedConfigId}
              onClick={async () => {
                setSyncing(true)
                setSyncProgress(0)
                setSyncLogs(['[INFO] 正在建立同步连接...'])
                setSyncModalVisible(true)

                try {
                  const snapshot = readAuthSnapshot()
                  const token = snapshot?.token || ''
                  const eventSource = new EventSource(
                    `/api/metadata/configs/${selectedConfigId}/sync/stream?token=${token}`,
                  )

                  eventSource.onmessage = (event) => {
                    const data = JSON.parse(event.data)
                    if (data.percent === -1) {
                      setSyncLogs((prev) => [...prev, `[ERROR] ${data.message}`])
                      eventSource.close()
                      setSyncing(false)
                      return
                    }

                    setSyncProgress(data.percent)
                    setSyncLogs((prev) => [...prev, `[INFO] ${data.message}`])

                    if (data.percent === 100) {
                      message.success('同步任务已完成')
                      eventSource.close()
                      setSyncing(false)
                    }
                  }

                  eventSource.onerror = (err) => {
                    console.error('SSE Error:', err)
                    setSyncLogs((prev) => [...prev, '[ERROR] 连接中断，请刷新页面重试'])
                    eventSource.close()
                    setSyncing(false)
                  }
                } catch (error) {
                  message.error((error as Error).message)
                  setSyncing(false)
                }
              }}
            >
              同步知识库
            </Button>
          </div>
        </Card>

        <div className="side-panel">
          <div className="yaml-preview-container">
            <div className="yaml-preview-header">
              <span className="yaml-preview-title">YAML Preview</span>
              <Space>
                <Button
                  type="text"
                  size="small"
                  icon={<CopyOutlined />}
                  style={{ color: '#94a3b8' }}
                  onClick={() => {
                    void navigator.clipboard.writeText(yamlPreview)
                    message.success('已复制到剪贴板')
                  }}
                />
                <Button
                  type="text"
                  size="small"
                  icon={<FullscreenOutlined />}
                  style={{ color: '#94a3b8' }}
                  onClick={() => setYamlModalVisible(true)}
                />
              </Space>
            </div>
            <pre className="yaml-preview">
              {yamlPreview || '# 点击“更新预览”查看 YAML 内容'}
            </pre>
          </div>

          <Modal
            title="YAML 预览 (全屏)"
            open={yamlModalVisible}
            onCancel={() => setYamlModalVisible(false)}
            width="80%"
            footer={[
              <Button key="copy" onClick={() => {
                void navigator.clipboard.writeText(yamlPreview)
                message.success('已复制到剪贴板')
              }}>
                复制内容
              </Button>,
              <Button key="close" type="primary" onClick={() => setYamlModalVisible(false)}>
                关闭
              </Button>,
            ]}
          >
            <div
              style={{
                background: '#1e293b',
                padding: '24px',
                borderRadius: '8px',
                maxHeight: '70vh',
                overflowY: 'auto',
              }}
            >
              <pre
                style={{
                  margin: 0,
                  fontFamily: "'Fira Code', 'Cascadia Code', monospace",
                  fontSize: '14px',
                  color: '#e2e8f0',
                  lineHeight: '1.6',
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-all',
                }}
              >
                {yamlPreview}
              </pre>
            </div>
          </Modal>

          <Card
            title="历史版本"
            className="history-card"
            size="small"
            extra={<Typography.Link onClick={loadConfigs}>刷新</Typography.Link>}
          >
            <div style={{ maxHeight: 400, overflowY: 'auto' }}>
              {configs.length === 0 ? (
                <Empty description="暂无记录" />
              ) : (
                configs.map((item) => (
                  <div
                    key={item.id}
                    className={`history-item ${
                      selectedConfigId === item.id ? 'active' : ''
                    }`}
                    onClick={() => void handleSelectConfig(item.id)}
                  >
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        fontWeight: 600,
                      }}
                    >
                      <span>{item.config_name}</span>
                      <Button
                        type="text"
                        danger
                        size="small"
                        icon={<DeleteOutlined />}
                        onClick={async (e) => {
                          e.stopPropagation()
                          try {
                            await removeMetadataConfig(item.id)
                            message.success('配置已删除')
                            if (selectedConfigId === item.id) {
                              setSelectedConfigId(null)
                              setDraft(emptyDraft)
                              setConfigName('')
                              setDescription('')
                              setYamlPreview('')
                            }
                            void loadConfigs()
                          } catch (error) {
                            message.error((error as Error).message)
                          }
                        }}
                      />
                    </div>
                    <div
                      style={{
                        fontSize: 12,
                        color: '#64748b',
                        marginTop: 4,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {item.description || '无描述'}
                    </div>
                    <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 4 }}>
                      {dayjs(item.updated_at).format('YYYY-MM-DD HH:mm:ss')}
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>

      <Modal
        title={
          <Space>
            <SyncOutlined spin={syncing} />
            <span>知识库同步进度</span>
          </Space>
        }
        open={syncModalVisible}
        onCancel={() => !syncing && setSyncModalVisible(false)}
        footer={[
          <Button
            key="close"
            type="primary"
            disabled={syncing}
            onClick={() => setSyncModalVisible(false)}
          >
            完成
          </Button>,
        ]}
        width={600}
        maskClosable={false}
      >
        <div style={{ marginBottom: 24 }}>
          <Progress
            percent={syncProgress}
            status={syncing ? 'active' : syncProgress === 100 ? 'success' : 'exception'}
            strokeColor={{
              '0%': '#108ee9',
              '100%': '#87d068',
            }}
          />
        </div>
        <div
          style={{
            height: 300,
            background: '#1e1e1e',
            borderRadius: 8,
            padding: 16,
            overflowY: 'auto',
            fontFamily: 'monospace',
            color: '#d4d4d4',
            fontSize: 12,
            lineHeight: 1.6,
          }}
        >
          {syncLogs.map((log, index) => (
            <div key={index} style={{ marginBottom: 4 }}>
              <span style={{ color: log.includes('[ERROR]') ? '#f85149' : '#8b949e', marginRight: 8 }}>
                {dayjs().format('HH:mm:ss')}
              </span>
              <span style={{ color: log.includes('[ERROR]') ? '#f85149' : log.includes('[SUCCESS]') ? '#7ee787' : '#d4d4d4' }}>
                {log}
              </span>
            </div>
          ))}
          <div ref={logEndRef} />
        </div>
      </Modal>
    </div>
  )
}

function AppShell({
  darkMode,
  onToggleTheme,
  onLogout,
}: {
  darkMode: boolean
  onToggleTheme: () => void
  onLogout: () => void
}) {
  const navigate = useNavigate()
  const location = useLocation()
  const auth = readAuthSnapshot()
  const isAdmin = auth?.role === 'admin'
  const items = [
    { key: '/chat', icon: <MessageOutlined />, label: '数据提取' },
    ...(isAdmin
      ? [
          { key: '/metadata', icon: <DatabaseOutlined />, label: '元数据管理' },
          { key: '/skills', icon: <ReadOutlined />, label: '技能知识库' },
          { key: '/permissions', icon: <LockOutlined />, label: '权限管理' },
        ]
      : []),
  ]

  return (
    <Layout style={{ height: '100vh', overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      <Header 
        className="app-header" 
        style={{ 
          flexShrink: 0, 
          display: 'flex', 
          alignItems: 'center', 
          justifyContent: 'space-between',
          padding: '0 24px',
          height: 64,
          background: darkMode ? '#141414' : '#fff',
          borderBottom: `1px solid ${darkMode ? 'rgba(255,255,255,0.1)' : 'rgba(0,0,0,0.06)'}`,
          zIndex: 1000
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', flex: 1 }}>
          <div className="brand" style={{ marginRight: 48, fontSize: 20, fontWeight: 700, color: '#5b6cff', whiteSpace: 'nowrap' }}>
            NovaSQL
          </div>
          <Menu
            mode="horizontal"
            selectedKeys={[location.pathname]}
            items={items}
            onClick={({ key }) => navigate(key)}
            style={{ 
              borderBottom: 'none', 
              background: 'transparent',
              minWidth: 400,
              flex: 1
            }}
          />
        </div>

        <Space size="large">
          <Button
            type="text"
            icon={<BulbOutlined />}
            onClick={onToggleTheme}
            style={{ display: 'flex', alignItems: 'center' }}
          >
            {darkMode ? '亮色模式' : '深色模式'}
          </Button>
          <div
            style={{
              width: 1,
              height: 24,
              background: darkMode ? 'rgba(255,255,255,0.12)' : 'rgba(0,0,0,0.06)',
            }}
          />
          <Space size="middle">
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <Avatar
                style={{ 
                  backgroundColor: darkMode ? '#3f4ed9' : '#5b6cff',
                  verticalAlign: 'middle',
                  boxShadow: '0 2px 8px rgba(91, 108, 255, 0.2)'
                }}
                size="small"
              >
                {(auth?.userName || 'U').charAt(0).toUpperCase()}
              </Avatar>
              <div style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.2 }}>
                <Space size={4}>
                  <Typography.Text strong style={{ fontSize: 14 }}>
                    {auth?.userName || '未命名用户'}
                  </Typography.Text>
                  {isAdmin && (
                    <Tag color="gold" style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px', borderRadius: 4 }}>
                      管理员
                    </Tag>
                  )}
                  <div
                    style={{
                      width: 6,
                      height: 6,
                      borderRadius: '50%',
                      background: '#52c41a',
                      boxShadow: '0 0 4px #52c41a'
                    }}
                  />
                </Space>
                {auth?.userId && (
                  <Typography.Text
                    type="secondary"
                    ellipsis={{ tooltip: auth.userId }}
                    style={{ fontSize: 11, maxWidth: 120, opacity: 0.8 }}
                  >
                    ID: {auth.userId}
                  </Typography.Text>
                )}
              </div>
            </div>
          </Space>
          <Button
            danger
            type="text"
            icon={<LogoutOutlined />}
            onClick={onLogout}
          >
            退出登录
          </Button>
        </Space>
      </Header>
      <Content className="page-shell" style={{ flex: 1, overflow: 'auto' }}>
        <Outlet />
      </Content>
    </Layout>
  )
}

function App() {
  const [darkMode, setDarkMode] = useState(
    () => window.localStorage.getItem('novasql-theme') === 'dark',
  )
  const [authVersion, setAuthVersion] = useState(0)

  useEffect(() => {
    window.localStorage.setItem('novasql-theme', darkMode ? 'dark' : 'light')
    document.documentElement.setAttribute('data-theme', darkMode ? 'dark' : 'light')
  }, [darkMode])

  return (
    <ConfigProvider
      theme={{
        algorithm: darkMode ? theme.darkAlgorithm : theme.defaultAlgorithm,
        token: {
          colorPrimary: '#5b6cff',
          borderRadius: 12,
        },
      }}
    >
      <AntdApp>
        <BrowserRouter>
          <Routes>
            <Route
              path="/login"
              element={
                <LoginPage onLoginSuccess={() => setAuthVersion((value) => value + 1)} />
              }
            />
            <Route element={<ProtectedRoute key={authVersion} />}>
              <Route
                element={
                  <AppShell
                    darkMode={darkMode}
                    onToggleTheme={() => setDarkMode((value) => !value)}
                    onLogout={() => {
                      clearAuthSnapshot()
                      setAuthVersion((value) => value + 1)
                    }}
                  />
                }
              >
                <Route index element={<Navigate to="/chat" replace />} />
                <Route path="/chat" element={<ChatPage />} />
                <Route element={<AdminRoute />}>
                  <Route path="/metadata" element={<MetadataPage />} />
                  <Route path="/skills" element={<SkillsPage />} />
                  <Route path="/permissions" element={<PermissionsPage />} />
                </Route>
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/chat" replace />} />
          </Routes>
        </BrowserRouter>
      </AntdApp>
    </ConfigProvider>
  )
}

export default App
