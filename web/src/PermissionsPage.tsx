import {
  CheckCircleFilled,
  CrownOutlined,
  DatabaseOutlined,
  EyeInvisibleOutlined,
  LockOutlined,
  ReloadOutlined,
  SaveOutlined,
  SearchOutlined,
  TeamOutlined,
  UserOutlined,
} from '@ant-design/icons'
import {
  App as AntdApp,
  Badge,
  Button,
  Card,
  Checkbox,
  Col,
  Collapse,
  Empty,
  Input,
  Popconfirm,
  Row,
  Select,
  Space,
  Spin,
  Switch,
  Tag,
  Tooltip,
  Typography,
} from 'antd'
import { useEffect, useMemo, useState } from 'react'

import {
  listTablesWithColumns,
  listUserPermissions,
  readAuthSnapshot,
  updateUserPermissions,
  updateUserRole,
  type TableWithColumns,
  type UserPermissionSummary,
} from './api'

const { Text, Title } = Typography

// ─── 统计卡片 ───────────────────────────────────────────────────────────────

function StatsBar({
  users,
  editState,
}: {
  users: UserPermissionSummary[]
  editState: Record<string, { allowedTableIds: Set<string>; deniedColumnIds: Set<string> }>
}) {
  const adminCount = users.filter((u) => u.role === 'admin').length
  const regularCount = users.length - adminCount
  const configuredCount = users.filter(
    (u) => u.role !== 'admin' && (editState[u.user_id]?.allowedTableIds.size ?? 0) > 0,
  ).length

  return (
    <Row gutter={16} style={{ marginBottom: 24 }}>
      {[
        {
          title: '总用户数',
          value: users.length,
          icon: <TeamOutlined />,
          color: '#5b6cff',
          bg: '#f0f1ff',
        },
        {
          title: '管理员',
          value: adminCount,
          icon: <CrownOutlined />,
          color: '#d48806',
          bg: '#fffbe6',
        },
        {
          title: '普通用户',
          value: regularCount,
          icon: <UserOutlined />,
          color: '#1677ff',
          bg: '#e6f4ff',
        },
        {
          title: '已配置权限',
          value: configuredCount,
          icon: <CheckCircleFilled />,
          color: '#52c41a',
          bg: '#f6ffed',
        },
      ].map((item) => (
        <Col key={item.title} xs={12} sm={6}>
          <Card
            size="small"
            style={{ borderRadius: 12, border: 'none', background: item.bg }}
            styles={{ body: { padding: '16px 20px' } }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <div
                style={{
                  width: 40,
                  height: 40,
                  borderRadius: 10,
                  background: item.color + '20',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 18,
                  color: item.color,
                  flexShrink: 0,
                }}
              >
                {item.icon}
              </div>
              <div>
                <div style={{ fontSize: 22, fontWeight: 700, color: item.color, lineHeight: 1.2 }}>
                  {item.value}
                </div>
                <div style={{ fontSize: 12, color: '#888', marginTop: 2 }}>{item.title}</div>
              </div>
            </div>
          </Card>
        </Col>
      ))}
    </Row>
  )
}

// ─── 用户列表项 ─────────────────────────────────────────────────────────────

function UserListItem({
  user,
  isSelected,
  isCurrentUser,
  allowedCount,
  onClick,
}: {
  user: UserPermissionSummary
  isSelected: boolean
  isCurrentUser: boolean
  allowedCount: number
  onClick: () => void
}) {
  const isAdmin = user.role === 'admin'

  return (
    <div
      onClick={onClick}
      style={{
        padding: '12px 16px',
        cursor: 'pointer',
        borderRadius: 10,
        marginBottom: 4,
        background: isSelected ? '#5b6cff12' : 'transparent',
        border: isSelected ? '1px solid #5b6cff40' : '1px solid transparent',
        transition: 'all 0.15s',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        {/* 头像 */}
        <div
          style={{
            width: 36,
            height: 36,
            borderRadius: '50%',
            background: isAdmin
              ? 'linear-gradient(135deg,#f7c948,#e8a100)'
              : 'linear-gradient(135deg,#667eea,#5b6cff)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            color: '#fff',
            fontWeight: 700,
            fontSize: 15,
            flexShrink: 0,
          }}
        >
          {(user.user_name ?? 'U').charAt(0).toUpperCase()}
        </div>

        {/* 信息 */}
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'nowrap' }}>
            <Text
              strong
              ellipsis
              style={{ fontSize: 13, maxWidth: 110, color: isSelected ? '#5b6cff' : undefined }}
            >
              {user.user_name ?? user.user_id}
            </Text>
            {isCurrentUser && (
              <Tag color="green" style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px' }}>
                我
              </Tag>
            )}
          </div>
          <div style={{ marginTop: 3 }}>
            {isAdmin ? (
              <Tag
                icon={<CrownOutlined />}
                color="gold"
                style={{ fontSize: 10, padding: '0 5px', lineHeight: '17px' }}
              >
                管理员
              </Tag>
            ) : (
              <Tag color="blue" style={{ fontSize: 10, padding: '0 5px', lineHeight: '17px' }}>
                {allowedCount > 0 ? `${allowedCount} 张表` : '未授权'}
              </Tag>
            )}
          </div>
        </div>

        {/* 选中指示器 */}
        {isSelected && (
          <div
            style={{
              width: 4,
              height: 32,
              borderRadius: 2,
              background: '#5b6cff',
              flexShrink: 0,
            }}
          />
        )}
      </div>
    </div>
  )
}

// ─── 权限编辑面板 ────────────────────────────────────────────────────────────

function PermissionEditor({
  user,
  tables,
  isCurrentUser,
  state,
  saving,
  togglingRole,
  onTableToggle,
  onColumnToggle,
  onSave,
  onRoleToggle,
}: {
  user: UserPermissionSummary
  tables: TableWithColumns[]
  isCurrentUser: boolean
  state: { allowedTableIds: Set<string>; deniedColumnIds: Set<string> }
  saving: boolean
  togglingRole: boolean
  onTableToggle: (tableId: string, checked: boolean) => void
  onColumnToggle: (columnId: string, denied: boolean) => void
  onSave: () => void
  onRoleToggle: () => void
}) {
  const isAdmin = user.role === 'admin'
  const selfDemotion = isCurrentUser && isAdmin

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      {/* 用户信息头部 */}
      <div
        style={{
          padding: '20px 24px',
          background: isAdmin
            ? 'linear-gradient(135deg,#fffbe6,#fff7cc)'
            : 'linear-gradient(135deg,#f0f1ff,#e8eaff)',
          borderRadius: '12px 12px 0 0',
          borderBottom: '1px solid #f0f0f0',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div
              style={{
                width: 48,
                height: 48,
                borderRadius: '50%',
                background: isAdmin
                  ? 'linear-gradient(135deg,#f7c948,#e8a100)'
                  : 'linear-gradient(135deg,#667eea,#5b6cff)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#fff',
                fontWeight: 700,
                fontSize: 20,
                boxShadow: '0 4px 12px rgba(0,0,0,0.15)',
              }}
            >
              {(user.user_name ?? 'U').charAt(0).toUpperCase()}
            </div>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Text strong style={{ fontSize: 16 }}>
                  {user.user_name ?? user.user_id}
                </Text>
                {isCurrentUser && <Tag color="green">当前账号</Tag>}
              </div>
              <Text type="secondary" style={{ fontSize: 12 }}>
                ID: {user.user_id}
              </Text>
            </div>
          </div>

          {/* 角色切换 */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {isAdmin ? '管理员' : '普通用户'}
            </Text>
            <Tooltip title={selfDemotion ? '不能降低自己的管理员权限' : isAdmin ? '降为普通用户' : '升为管理员'}>
              <Popconfirm
                title={isAdmin ? '确认将该用户降级为普通用户？' : '确认将该用户升级为管理员？'}
                description={
                  isAdmin
                    ? '降级后该用户将仅能访问已授权的数据表'
                    : '升级后该用户将拥有全部数据权限'
                }
                onConfirm={onRoleToggle}
                okText="确认"
                cancelText="取消"
                disabled={selfDemotion}
              >
                <Switch
                  checked={isAdmin}
                  loading={togglingRole}
                  disabled={selfDemotion}
                  checkedChildren={<CrownOutlined />}
                  unCheckedChildren={<UserOutlined />}
                  style={isAdmin ? { background: '#d48806' } : undefined}
                />
              </Popconfirm>
            </Tooltip>
          </div>
        </div>

        {/* 权限摘要 badge */}
        {!isAdmin && (
          <div style={{ display: 'flex', gap: 16, marginTop: 14 }}>
            <Badge
              count={state.allowedTableIds.size}
              showZero
              color="#5b6cff"
              style={{ fontSize: 11 }}
            >
              <Tag icon={<DatabaseOutlined />} color="blue" style={{ marginRight: 0 }}>
                已授权表
              </Tag>
            </Badge>
            <Badge
              count={state.deniedColumnIds.size}
              showZero
              color="#ff4d4f"
              style={{ fontSize: 11 }}
            >
              <Tag icon={<EyeInvisibleOutlined />} color="red" style={{ marginRight: 0 }}>
                屏蔽字段
              </Tag>
            </Badge>
          </div>
        )}
      </div>

      {/* 主体内容 */}
      <div style={{ flex: 1, overflow: 'auto', padding: '16px 24px' }}>
        {isAdmin ? (
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '60px 0',
              gap: 12,
            }}
          >
            <CrownOutlined style={{ fontSize: 48, color: '#d48806' }} />
            <Title level={5} style={{ margin: 0, color: '#d48806' }}>
              管理员拥有全部数据权限
            </Title>
            <Text type="secondary" style={{ textAlign: 'center', maxWidth: 280 }}>
              管理员账号无需配置数据权限，默认可访问所有数据表和字段
            </Text>
          </div>
        ) : tables.length === 0 ? (
          <Empty
            style={{ padding: '60px 0' }}
            description="暂无元数据表，请先在「元数据管理」页面同步数据"
          />
        ) : (
          <>
            <div style={{ marginBottom: 12, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                <LockOutlined style={{ marginRight: 4 }} />
                勾选表名授权访问；展开后可屏蔽敏感字段
              </Text>
              <Space size={8}>
                <Button
                  size="small"
                  onClick={() => tables.forEach((t) => onTableToggle(t.id, true))}
                >
                  全部授权
                </Button>
                <Button
                  size="small"
                  danger
                  onClick={() => tables.forEach((t) => onTableToggle(t.id, false))}
                >
                  全部撤销
                </Button>
              </Space>
            </div>

            <Collapse
              ghost
              style={{ background: 'transparent' }}
              items={tables.map((table) => {
                const allowed = state.allowedTableIds.has(table.id)
                const deniedInTable = table.columns.filter((c) =>
                  state.deniedColumnIds.has(c.id),
                ).length
                return {
                  key: table.id,
                  style: {
                    marginBottom: 8,
                    borderRadius: 10,
                    border: `1px solid ${allowed ? '#5b6cff30' : '#f0f0f0'}`,
                    background: allowed ? '#f8f9ff' : '#fafafa',
                    overflow: 'hidden',
                  },
                  label: (
                    <Row align="middle" gutter={8} wrap={false}>
                      <Col>
                        <Checkbox
                          checked={allowed}
                          onChange={(e) => onTableToggle(table.id, e.target.checked)}
                          onClick={(e) => e.stopPropagation()}
                        />
                      </Col>
                      <Col flex={1} style={{ minWidth: 0, overflow: 'hidden' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, overflow: 'hidden' }}>
                          <DatabaseOutlined style={{ color: allowed ? '#5b6cff' : '#bbb', flexShrink: 0 }} />
                          <Text strong style={{ color: allowed ? '#1a1a2e' : '#999', flexShrink: 0 }}>
                            {table.name}
                          </Text>
                          {table.description && (
                            <Text
                              type="secondary"
                              style={{ fontSize: 11, minWidth: 0, flex: 1 }}
                              ellipsis={{
                                tooltip: {
                                  title: table.description,
                                  placement: 'topLeft',
                                  overlayStyle: { maxWidth: 360 },
                                  overlayInnerStyle: { fontSize: 12, lineHeight: 1.8 },
                                },
                              }}
                            >
                              {table.description}
                            </Text>
                          )}
                        </div>
                      </Col>
                      <Col>
                        <Space size={6}>
                          {allowed && deniedInTable > 0 && (
                            <Tag color="red" style={{ fontSize: 10 }}>
                              屏蔽 {deniedInTable} 列
                            </Tag>
                          )}
                          <Tag
                            color={allowed ? 'success' : 'default'}
                            style={{ fontSize: 10 }}
                          >
                            {allowed ? '已授权' : '未授权'}
                          </Tag>
                        </Space>
                      </Col>
                    </Row>
                  ),
                  children: allowed ? (
                    <div style={{ padding: '4px 0 8px 28px' }}>
                      <div style={{ marginBottom: 10, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          <EyeInvisibleOutlined style={{ marginRight: 4 }} />
                          勾选字段表示对该用户屏蔽（不可见）
                        </Text>
                        <Space size={6}>
                          <Button
                            size="small"
                            onClick={() => table.columns.forEach((c) => onColumnToggle(c.id, false))}
                          >
                            全部显示
                          </Button>
                          <Button
                            size="small"
                            danger
                            onClick={() => table.columns.forEach((c) => onColumnToggle(c.id, true))}
                          >
                            全部屏蔽
                          </Button>
                        </Space>
                      </div>
                      <Row gutter={[8, 8]}>
                        {table.columns.map((col) => {
                          const isDenied = state.deniedColumnIds.has(col.id)
                          return (
                            <Col key={col.id} xs={24} sm={12} md={8}>
                              <div
                                style={{
                                  padding: '6px 10px',
                                  borderRadius: 6,
                                  border: `1px solid ${isDenied ? '#ffccc7' : '#e8e8e8'}`,
                                  background: isDenied ? '#fff2f0' : '#fff',
                                  transition: 'all 0.15s',
                                }}
                              >
                                <Checkbox
                                  checked={isDenied}
                                  onChange={(e) => onColumnToggle(col.id, e.target.checked)}
                                >
                                  <Text
                                    delete={isDenied}
                                    type={isDenied ? 'secondary' : undefined}
                                    style={{ fontSize: 13 }}
                                  >
                                    {col.name}
                                  </Text>
                                </Checkbox>
                                {col.description && (
                                  <Text
                                    type="secondary"
                                    style={{ fontSize: 11, display: 'block', paddingLeft: 24, marginTop: 2 }}
                                    ellipsis={{
                                      tooltip: {
                                        title: col.description,
                                        overlayStyle: { maxWidth: 280 },
                                        overlayInnerStyle: { fontSize: 12, lineHeight: 1.8 },
                                      },
                                    }}
                                  >
                                    {col.description}
                                  </Text>
                                )}
                              </div>
                            </Col>
                          )
                        })}
                      </Row>
                    </div>
                  ) : (
                    <div style={{ padding: '8px 28px', color: '#bbb', fontSize: 12 }}>
                      先勾选左侧复选框授权此表，再配置字段可见性
                    </div>
                  ),
                }
              })}
            />
          </>
        )}
      </div>

      {/* 底部保存栏 */}
      {!isAdmin && (
        <div
          style={{
            padding: '12px 24px',
            borderTop: '1px solid #f0f0f0',
            display: 'flex',
            justifyContent: 'flex-end',
          }}
        >
          <Button
            type="primary"
            icon={<SaveOutlined />}
            loading={saving}
            onClick={onSave}
            style={{ minWidth: 120 }}
          >
            保存权限配置
          </Button>
        </div>
      )}
    </div>
  )
}

// ─── 主页面 ──────────────────────────────────────────────────────────────────

export default function PermissionsPage() {
  const { message } = AntdApp.useApp()
  const currentAuth = readAuthSnapshot()

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [togglingRole, setTogglingRole] = useState(false)

  const [tables, setTables] = useState<TableWithColumns[]>([])
  const [users, setUsers] = useState<UserPermissionSummary[]>([])
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null)
  const [editState, setEditState] = useState<
    Record<string, { allowedTableIds: Set<string>; deniedColumnIds: Set<string> }>
  >({})

  const [searchText, setSearchText] = useState('')
  const [roleFilter, setRoleFilter] = useState<'all' | 'admin' | 'user'>('all')

  const loadData = async () => {
    setLoading(true)
    try {
      const [tablesData, usersData] = await Promise.all([
        listTablesWithColumns(),
        listUserPermissions(),
      ])
      setTables(tablesData)
      setUsers(usersData)
      const initial: typeof editState = {}
      for (const u of usersData) {
        initial[u.user_id] = {
          allowedTableIds: new Set(u.allowed_table_ids),
          deniedColumnIds: new Set(u.denied_column_ids),
        }
      }
      setEditState(initial)
      if (!selectedUserId && usersData.length > 0) {
        setSelectedUserId(usersData[0].user_id)
      }
    } catch (e) {
      message.error((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadData()
  }, [])

  // 过滤后的用户列表
  const filteredUsers = useMemo(() => {
    return users.filter((u) => {
      const matchName = !searchText || (u.user_name ?? '').toLowerCase().includes(searchText.toLowerCase())
      const matchRole = roleFilter === 'all' || u.role === roleFilter
      return matchName && matchRole
    })
  }, [users, searchText, roleFilter])

  const selectedUser = users.find((u) => u.user_id === selectedUserId) ?? null

  const handleTableToggle = (tableId: string, checked: boolean) => {
    if (!selectedUserId) return
    setEditState((prev) => {
      const s = prev[selectedUserId]
      const allowedTableIds = new Set(s.allowedTableIds)
      const deniedColumnIds = new Set(s.deniedColumnIds)
      if (checked) {
        allowedTableIds.add(tableId)
      } else {
        allowedTableIds.delete(tableId)
        tables.find((t) => t.id === tableId)?.columns.forEach((c) => deniedColumnIds.delete(c.id))
      }
      return { ...prev, [selectedUserId]: { allowedTableIds, deniedColumnIds } }
    })
  }

  const handleColumnToggle = (columnId: string, denied: boolean) => {
    if (!selectedUserId) return
    setEditState((prev) => {
      const deniedColumnIds = new Set(prev[selectedUserId].deniedColumnIds)
      denied ? deniedColumnIds.add(columnId) : deniedColumnIds.delete(columnId)
      return { ...prev, [selectedUserId]: { ...prev[selectedUserId], deniedColumnIds } }
    })
  }

  const handleSave = async () => {
    if (!selectedUserId) return
    const s = editState[selectedUserId]
    setSaving(true)
    try {
      await updateUserPermissions(selectedUserId, {
        allowed_table_ids: Array.from(s.allowedTableIds),
        denied_column_ids: Array.from(s.deniedColumnIds),
      })
      // 同步回 users 列表的 allowed_table_ids（让统计卡片实时更新）
      setUsers((prev) =>
        prev.map((u) =>
          u.user_id === selectedUserId
            ? { ...u, allowed_table_ids: Array.from(s.allowedTableIds), denied_column_ids: Array.from(s.deniedColumnIds) }
            : u,
        ),
      )
      message.success('权限配置已保存')
    } catch (e) {
      message.error((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  const handleRoleToggle = async () => {
    if (!selectedUser) return
    const newRole = selectedUser.role === 'admin' ? 'user' : 'admin'
    if (selectedUser.user_id === currentAuth?.userId && newRole !== 'admin') {
      message.warning('不能降低自己的管理员权限')
      return
    }
    setTogglingRole(true)
    try {
      const updated = await updateUserRole(selectedUser.user_id, newRole)
      setUsers((prev) =>
        prev.map((u) => (u.user_id === selectedUser.user_id ? { ...u, role: updated.role } : u)),
      )
      message.success(newRole === 'admin' ? '已升级为管理员' : '已降级为普通用户')
    } catch (e) {
      message.error((e as Error).message)
    } finally {
      setTogglingRole(false)
    }
  }

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
        <Spin size="large" tip="加载中..." />
      </div>
    )
  }

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', padding: '24px', gap: 20, overflow: 'hidden' }}>
      {/* 页头 */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', flexShrink: 0 }}>
        <div>
          <Title level={4} style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <LockOutlined style={{ color: '#5b6cff' }} />
            数据权限管理
          </Title>
          <Text type="secondary" style={{ fontSize: 13 }}>
            管理用户角色与数据访问权限，精确控制可访问的表和字段
          </Text>
        </div>
        <Button icon={<ReloadOutlined />} onClick={loadData}>
          刷新
        </Button>
      </div>

      {/* 统计卡片 */}
      <div style={{ flexShrink: 0 }}>
        <StatsBar users={users} editState={editState} />
      </div>

      {/* 主体：左右分栏 */}
      <div style={{ flex: 1, display: 'flex', gap: 16, minHeight: 0 }}>
        {/* 左侧：用户列表 */}
        <div
          style={{
            width: 260,
            flexShrink: 0,
            display: 'flex',
            flexDirection: 'column',
            background: '#fff',
            borderRadius: 12,
            border: '1px solid #f0f0f0',
            overflow: 'hidden',
          }}
        >
          {/* 搜索和筛选 */}
          <div style={{ padding: '12px 12px 8px', borderBottom: '1px solid #f5f5f5', flexShrink: 0 }}>
            <Input
              prefix={<SearchOutlined style={{ color: '#bbb' }} />}
              placeholder="搜索用户名..."
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              allowClear
              style={{ marginBottom: 8, borderRadius: 8 }}
            />
            <Select
              value={roleFilter}
              onChange={(v) => setRoleFilter(v)}
              style={{ width: '100%', borderRadius: 8 }}
              options={[
                { label: '全部角色', value: 'all' },
                { label: '管理员', value: 'admin' },
                { label: '普通用户', value: 'user' },
              ]}
            />
          </div>

          {/* 用户列表 */}
          <div style={{ flex: 1, overflow: 'auto', padding: '8px' }}>
            {filteredUsers.length === 0 ? (
              <div style={{ padding: '40px 0', textAlign: 'center' }}>
                <Text type="secondary" style={{ fontSize: 13 }}>
                  没有匹配的用户
                </Text>
              </div>
            ) : (
              filteredUsers.map((user) => (
                <UserListItem
                  key={user.user_id}
                  user={user}
                  isSelected={user.user_id === selectedUserId}
                  isCurrentUser={user.user_id === currentAuth?.userId}
                  allowedCount={editState[user.user_id]?.allowedTableIds.size ?? 0}
                  onClick={() => setSelectedUserId(user.user_id)}
                />
              ))
            )}
          </div>

          {/* 底部计数 */}
          <div
            style={{
              padding: '8px 16px',
              borderTop: '1px solid #f5f5f5',
              flexShrink: 0,
              background: '#fafafa',
            }}
          >
            <Text type="secondary" style={{ fontSize: 12 }}>
              共 {filteredUsers.length} / {users.length} 名用户
            </Text>
          </div>
        </div>

        {/* 右侧：权限编辑面板 */}
        <div
          style={{
            flex: 1,
            minWidth: 0,
            background: '#fff',
            borderRadius: 12,
            border: '1px solid #f0f0f0',
            overflow: 'hidden',
            display: 'flex',
            flexDirection: 'column',
          }}
        >
          {selectedUser && editState[selectedUser.user_id] ? (
            <PermissionEditor
              user={selectedUser}
              tables={tables}
              isCurrentUser={selectedUser.user_id === currentAuth?.userId}
              state={editState[selectedUser.user_id]}
              saving={saving}
              togglingRole={togglingRole}
              onTableToggle={handleTableToggle}
              onColumnToggle={handleColumnToggle}
              onSave={handleSave}
              onRoleToggle={handleRoleToggle}
            />
          ) : (
            <div
              style={{
                flex: 1,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 12,
                color: '#bbb',
              }}
            >
              <UserOutlined style={{ fontSize: 48 }} />
              <Text type="secondary">从左侧选择一个用户以配置权限</Text>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
