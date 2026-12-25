import axios from 'axios'

export interface AccessTokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user_id: string
  user_name?: string | null
  role: string
}

export interface SessionItem {
  thread_id: string
  session_title?: string | null
  session_status: string
  checkpoint_thread_id: string
  last_message_at?: string | null
  created_at: string
  updated_at: string
}

export interface ConversationTurn {
  turn_number: number
  user_message: string
  assistant_message: string
  resolved_query: string
  generated_sql?: string | null
  sql_result?: Array<Record<string, unknown>> | null
  created_at: string
  need_clarification?: boolean
  export_path?: string
}

export interface MetadataColumnDraft {
  name: string
  role: string
  description: string
  alias: string[]
  sync: boolean
}

export interface MetadataTableDraft {
  name: string
  role: string
  description: string
  columns: MetadataColumnDraft[]
}

export interface MetadataMetricDraft {
  name: string
  description: string
  relevant_columns: string[]
  alias: string[]
  sql_examples: string[]
}

export interface MetadataDraft {
  tables: MetadataTableDraft[]
  metrics: MetadataMetricDraft[]
}

export interface MetadataConfig {
  id: number
  config_name: string
  description?: string | null
  content: string
  created_by?: string | null
  updated_by?: string | null
  created_at: string
  updated_at: string
}

export interface Text2SQLResponse {
  turn_number: number
  query: string
  sql?: string | null
  sql_result: Array<Record<string, unknown>>
  answer: string
  cached: boolean
  intent_type?: 'sql' | 'chat' | 'clarify'
  need_clarification?: boolean
  export_path?: string | null
}

export interface Text2SQLStreamEvent {
  type: string
  data?: unknown
  step?: string
  status?: string
}

export interface SampleCandidate {
  table_name: string
  column_name: string
  confidence: number
  reason: string
}

export interface SampleColumnMatch {
  csv_column: string
  candidates: SampleCandidate[]
}

export interface SampleMatchResponse {
  upload_id: string
  columns: string[]
  row_count: number
  truncated: boolean
  preview_rows: Array<Record<string, string>>
  matches: SampleColumnMatch[]
}

export interface SampleMapping {
  csv_column: string
  table_name: string
  column_name: string
}

export interface SampleQueryResponse {
  sql: string
  matched_table: string
  row_count: number
  rows: Array<Record<string, unknown>>
  export_path?: string | null
}

export interface SampleExtractResponse {
  turn_number?: number | null
  query: string
  sql: string
  row_count: number
  rows: Array<Record<string, unknown>>
  answer: string
  sample_table: string
  export_path?: string | null
  need_clarification?: boolean
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface SkillItem {
  id: string
  name: string
  description?: string | null
  category?: string | null
  tags?: string[] | null
  author?: string | null
  version?: string | null
  created_at: string
  updated_at: string
}

export interface SkillKnowledgeItem {
  id: string
  skill_id: string
  content: string
  metadata: Record<string, any>
  score?: number | null
}

const TOKEN_KEY = 'data-agent-token'
const USER_KEY = 'data-agent-user'

export interface AuthSnapshot {
  token: string
  userId: string
  userName?: string | null
  role: string
}

export function readAuthSnapshot(): AuthSnapshot | null {
  const token = window.localStorage.getItem(TOKEN_KEY)
  const rawUser = window.localStorage.getItem(USER_KEY)
  if (!token || !rawUser) {
    return null
  }
  try {
    const user = JSON.parse(rawUser) as Omit<AuthSnapshot, 'token'>
    return { token, role: user.role ?? 'user', userId: user.userId, userName: user.userName }
  } catch {
    window.localStorage.removeItem(TOKEN_KEY)
    window.localStorage.removeItem(USER_KEY)
    return null
  }
}

export function persistAuthSnapshot(snapshot: AuthSnapshot): void {
  window.localStorage.setItem(TOKEN_KEY, snapshot.token)
  window.localStorage.setItem(
    USER_KEY,
    JSON.stringify({
      userId: snapshot.userId,
      userName: snapshot.userName,
      role: snapshot.role,
    }),
  )
}

export function clearAuthSnapshot(): void {
  window.localStorage.removeItem(TOKEN_KEY)
  window.localStorage.removeItem(USER_KEY)
}

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '',
  timeout: 30000,
})

function buildApiUrl(path: string): string {
  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? window.location.origin
  return new URL(path, baseUrl).toString()
}

apiClient.interceptors.request.use((config) => {
  const auth = readAuthSnapshot()
  if (auth?.token) {
    config.headers.Authorization = `Bearer ${auth.token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const message =
      (error.response?.data?.message as string | undefined) ||
      error.message ||
      '请求失败'
    if (error.response?.status === 401 && !window.location.pathname.includes('/login')) {
      clearAuthSnapshot()
      window.location.href = '/login'
    }
    return Promise.reject(new Error(message))
  },
)

export async function register(payload: {
  user_name: string
  password: string
  confirm_password: string
}): Promise<AccessTokenResponse> {
  const { data } = await apiClient.post<AccessTokenResponse>(
    '/api/auth/register',
    payload,
  )
  return data
}

export async function login(payload: {
  user_name: string
  password: string
}): Promise<AccessTokenResponse> {
  const { data } = await apiClient.post<AccessTokenResponse>(
    '/api/auth/login',
    payload,
  )
  return data
}

export async function listSessions(
  page = 1,
  pageSize = 10,
): Promise<PaginatedResponse<SessionItem>> {
  const { data } = await apiClient.get<PaginatedResponse<SessionItem>>(
    '/api/sessions',
    {
      params: { page, page_size: pageSize },
    },
  )
  return data
}

export async function createSession(
  sessionTitle?: string,
): Promise<SessionItem> {
  const { data } = await apiClient.post<SessionItem>('/api/sessions', {
    session_title: sessionTitle,
  })
  return data
}

export async function removeSession(threadId: string): Promise<void> {
  await apiClient.delete(`/api/sessions/${threadId}`)
}

export async function updateSession(
  threadId: string,
  payload: { session_title?: string; session_status?: string },
): Promise<SessionItem> {
  const { data } = await apiClient.patch<SessionItem>(
    `/api/sessions/${threadId}`,
    payload,
  )
  return data
}

export async function getMessages(
  threadId: string,
  page = 1,
  pageSize = 20,
): Promise<PaginatedResponse<ConversationTurn>> {
  const { data } = await apiClient.get<PaginatedResponse<ConversationTurn>>(
    `/api/sessions/${threadId}/messages`,
    {
      params: { page, page_size: pageSize },
    },
  )
  return data
}

export async function sendMessage(
  threadId: string,
  message: string,
): Promise<Text2SQLResponse> {
  const { data } = await apiClient.post<Text2SQLResponse>(
    `/api/sessions/${threadId}/messages`,
    { message },
  )
  return data
}

function parseSseEvent(block: string): { event: string; data: string } | null {
  const lines = block
    .split('\n')
    .map((line) => line.trimEnd())
    .filter(Boolean)
  if (lines.length === 0) {
    return null
  }
  let event = 'message'
  const dataLines: string[] = []
  for (const line of lines) {
    if (line.startsWith('event:')) {
      event = line.slice(6).trim()
      continue
    }
    if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trim())
    }
  }
  return { event, data: dataLines.join('\n') }
}

export async function streamText2SQL(
  threadId: string,
  message: string,
  handlers: {
    onEvent?: (event: Text2SQLStreamEvent) => void
    /** 提数落盘路径（目录或 .csv），为空则只在线展示 */
    exportPath?: string
  } = {},
): Promise<Text2SQLResponse | null> {
  const auth = readAuthSnapshot()
  // 优先使用会话内流式接口
  const apiUrl = buildApiUrl(`/api/sessions/${threadId}/messages/stream`)
  
  const response = await fetch(apiUrl, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(auth?.token ? { Authorization: `Bearer ${auth.token}` } : {}),
    },
    body: JSON.stringify({
      message,
      timeout_seconds: 60,
      use_cache: false,
      export_path: handlers.exportPath || undefined,
    }),
  })

  if (!response.ok) {
    let errorMessage = '流式请求失败'
    try {
      const payload = (await response.json()) as { message?: string }
      errorMessage = payload.message || errorMessage
    } catch {
      errorMessage = response.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }

  if (!response.body) {
    throw new Error('浏览器不支持当前流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let finalPayload: Text2SQLResponse | null = null

  while (true) {
    const { done, value } = await reader.read()
    if (done) {
      break
    }

    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() ?? ''

    for (const block of blocks) {
      const parsedBlock = parseSseEvent(block)
      if (!parsedBlock || !parsedBlock.data) {
        continue
      }
      const payload = JSON.parse(parsedBlock.data) as Text2SQLStreamEvent
      handlers.onEvent?.(payload)
      if (payload.type === 'error') {
        const messageText =
          (payload.data as { message?: string } | undefined)?.message ||
          '流式请求失败'
        throw new Error(messageText)
      }
      if (payload.type === 'final') {
        finalPayload = {
          ...(payload.data as Omit<Text2SQLResponse, 'cached'>),
          cached: false,
        }
      }
    }
  }

  return finalPayload
}

export interface ExportCsvResult {
  blob: Blob
  fileName: string
  savedPath: string
  rowCount: number
  fallback: boolean
}

/**
 * 导出某一轮查询结果：服务端先落盘到本地导出目录，再以附件返回同一份 CSV。
 * 落盘路径通过响应头返回，前端提示用户文件实际位置。
 */
export async function exportTurnCsv(
  threadId: string,
  turnNumber: number,
): Promise<ExportCsvResult> {
  const auth = readAuthSnapshot()
  const response = await fetch(buildApiUrl('/api/export/csv'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(auth?.token ? { Authorization: `Bearer ${auth.token}` } : {}),
    },
    body: JSON.stringify({ thread_id: threadId, turn_number: turnNumber }),
  })

  if (!response.ok) {
    let errorMessage = '导出失败'
    try {
      const payload = (await response.json()) as { message?: string }
      errorMessage = payload.message || errorMessage
    } catch {
      errorMessage = response.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }

  const disposition = response.headers.get('content-disposition') ?? ''
  const matchedName = /filename="?([^";]+)"?/.exec(disposition)
  const fileName = matchedName?.[1] || 'novasql_export.csv'

  const rawPath = response.headers.get('x-export-path') ?? ''
  let savedPath = rawPath
  try {
    savedPath = decodeURIComponent(rawPath)
  } catch {
    savedPath = rawPath
  }

  return {
    blob: await response.blob(),
    fileName,
    savedPath,
    rowCount: Number(response.headers.get('x-export-rows') ?? 0),
    fallback: response.headers.get('x-export-fallback') === '1',
  }
}

export async function previewMetadata(
  configName: string,
  description: string,
  draft: MetadataDraft,
): Promise<{ yaml_content: string; draft: MetadataDraft }> {
  const { data } = await apiClient.post<{
    yaml_content: string
    draft: MetadataDraft
  }>('/api/metadata/preview', {
    config_name: configName,
    description,
    draft,
  })
  return data
}

export async function listMetadataConfigs(
  page = 1,
  pageSize = 10,
): Promise<PaginatedResponse<MetadataConfig>> {
  const { data } = await apiClient.get<PaginatedResponse<MetadataConfig>>(
    '/api/metadata/configs',
    {
      params: { page, page_size: pageSize },
    },
  )
  return data
}

export async function getMetadataConfig(
  configId: number,
): Promise<MetadataConfig & { draft: MetadataDraft }> {
  const { data } = await apiClient.get<MetadataConfig & { draft: MetadataDraft }>(
    `/api/metadata/configs/${configId}`,
  )
  return data
}

export async function removeMetadataConfig(configId: number): Promise<void> {
  await apiClient.delete(`/api/metadata/configs/${configId}`)
}

export async function saveMetadataConfig(
  configName: string,
  description: string,
  draft: MetadataDraft,
): Promise<MetadataConfig> {
  const { data } = await apiClient.post<MetadataConfig>(
    '/api/metadata/configs',
    {
      config_name: configName,
      description,
      draft,
    },
  )
  return data
}

export async function updateMetadataConfig(
  configId: number,
  configName: string,
  description: string,
  draft: MetadataDraft,
): Promise<MetadataConfig> {
  const { data } = await apiClient.put<MetadataConfig>(
    `/api/metadata/configs/${configId}`,
    {
      config_name: configName,
      description,
      draft,
    },
  )
  return data
}

export async function uploadMetadataFile(file: File): Promise<{
  file_name: string
  yaml_content: string
  draft: MetadataDraft
}> {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await apiClient.post<{
    file_name: string
    yaml_content: string
    draft: MetadataDraft
  }>('/api/metadata/configs/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

// ===== Skills =====

export async function listSkills(): Promise<SkillItem[]> {
  const response = await apiClient.get<SkillItem[]>('/api/skills')
  return response.data
}

export async function listSkillKnowledge(skillId: string): Promise<SkillKnowledgeItem[]> {
  const response = await apiClient.get<SkillKnowledgeItem[]>(`/api/skills/${skillId}/knowledge`)
  return response.data
}

export async function uploadSkillFile(payload: {
  text: string
  source: string
}): Promise<{ status: string; skill_id: string; skill_name: string }> {
  const response = await apiClient.post<{
    status: string
    skill_id: string
    skill_name: string
  }>('/api/skills/upload', payload)
  return response.data
}

export async function removeSkill(skillId: string): Promise<void> {
  await apiClient.delete(`/api/skills/${skillId}`)
}

export async function importSkillKnowledge(
  skillId: string,
  payload: { text: string; source?: string },
): Promise<void> {
  await apiClient.post(`/api/skills/${skillId}/knowledge`, payload)
}

// ===== Permissions =====

export interface ColumnBrief {
  id: string
  name: string
  description?: string | null
}

export interface TableWithColumns {
  id: string
  name: string
  description?: string | null
  columns: ColumnBrief[]
}

export interface UserPermissionSummary {
  user_id: string
  user_name?: string | null
  role: string
  allowed_table_ids: string[]
  denied_column_ids: string[]
}

export async function listTablesWithColumns(): Promise<TableWithColumns[]> {
  const { data } = await apiClient.get<TableWithColumns[]>('/api/permissions/tables')
  return data
}

export async function listUserPermissions(): Promise<UserPermissionSummary[]> {
  const { data } = await apiClient.get<UserPermissionSummary[]>('/api/permissions/users')
  return data
}

export async function updateUserPermissions(
  userId: string,
  payload: { allowed_table_ids: string[]; denied_column_ids: string[] },
): Promise<UserPermissionSummary> {
  const { data } = await apiClient.put<UserPermissionSummary>(
    `/api/permissions/users/${userId}`,
    payload,
  )
  return data
}

export async function updateUserRole(
  userId: string,
  role: string,
): Promise<UserPermissionSummary> {
  const { data } = await apiClient.patch<UserPermissionSummary>(
    `/api/permissions/users/${userId}/role`,
    { role },
  )
  return data
}

export async function matchSampleCsv(file: File): Promise<SampleMatchResponse> {
  const auth = readAuthSnapshot()
  const form = new FormData()
  form.append('file', file, file.name)
  const response = await fetch(buildApiUrl('/api/import/sample/match'), {
    method: 'POST',
    headers: auth?.token ? { Authorization: `Bearer ${auth.token}` } : {},
    body: form,
  })
  if (!response.ok) {
    let errorMessage = '样本解析失败'
    try {
      const payload = (await response.json()) as { message?: string }
      errorMessage = payload.message || errorMessage
    } catch {
      errorMessage = response.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }
  return (await response.json()) as SampleMatchResponse
}

export async function querySampleCsv(payload: {
  upload_id: string
  mappings: SampleMapping[]
  export_path?: string
  limit?: number
}): Promise<SampleQueryResponse> {
  const { data } = await apiClient.post<SampleQueryResponse>(
    '/api/import/sample/query',
    payload,
    { timeout: 120000 },
  )
  return data
}

export async function extractSampleData(payload: {
  upload_id: string
  requirement: string
  thread_id?: string
  export_path?: string
  hints?: SampleMapping[]
}): Promise<SampleExtractResponse> {
  const { data } = await apiClient.post<SampleExtractResponse>(
    '/api/import/sample/extract',
    payload,
    { timeout: 240000 },
  )
  return data
}
