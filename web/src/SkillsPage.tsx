import {
  BulbOutlined,
  CloudUploadOutlined,
  DeleteOutlined,
  InfoCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  ReadOutlined,
  EyeOutlined,
  FileMarkdownOutlined,
  UserOutlined,
  HistoryOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons'
import {
  Button,
  Card,
  Empty,
  List,
  Modal,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
  message,
  Tooltip,
  theme,
} from 'antd'
import type { UploadProps } from 'antd'
import dayjs from 'dayjs'
import { useEffect, useState } from 'react'
import { listSkills, removeSkill, importSkillKnowledge, listSkillKnowledge, uploadSkillFile, type SkillItem, type SkillKnowledgeItem } from './api'

const { useToken } = theme

const SKILL_MD_SAMPLE = `---
title: "活跃用户定义"
description: "定义平台活跃用户的计算口径与时间范围"
category: "RULE"
tags: ["用户", "活跃", "口径"]
author: "NovaSQL"
version: "1.0"
---

## 业务逻辑说明
活跃用户是指在统计周期内（默认30天）有实际支付行为的用户。

### 计算规则
- **口径**：count(distinct user_id)
- **条件**：is_paid = 1
- **时间**：order_date >= date_sub(current_date(), 30)

### SQL 示例
\`\`\`sql
SELECT count(distinct user_id) FROM fact_order WHERE is_paid = 1 AND order_date >= '2024-01-01'
\`\`\`
`

export default function SkillsPage() {
  const { token } = useToken()
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [loading, setLoading] = useState(false)
  const [createModalVisible, setCreateModalVisible] = useState(false)
  const [importModalVisible, setImportModalVisible] = useState(false)
  const [previewModalVisible, setPreviewModalVisible] = useState(false)
  const [sampleModalVisible, setSampleModalVisible] = useState(false)
  const [selectedSkill, setSelectedSkill] = useState<SkillItem | null>(null)
  const [knowledges, setKnowledges] = useState<SkillKnowledgeItem[]>([])
  const [loadingKnowledge, setLoadingKnowledge] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const loadSkills = async () => {
    setLoading(true)
    try {
      const data = await listSkills()
      setSkills(data)
    } catch (error) {
      console.error('Failed to load skills:', error)
      message.error(`加载技能列表失败: ${(error as Error).message}`)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadSkills()
  }, [])

  const handleUploadCreate = async (file: File) => {
    const reader = new FileReader()
    reader.onload = async (e) => {
      const text = e.target?.result as string
      try {
        setSubmitting(true)
        const result = await uploadSkillFile({
          text,
          source: file.name
        })
        message.success(`知识库 ${result.skill_name} 导入并创建成功`)
        setCreateModalVisible(false)
        void loadSkills()
      } catch (error) {
        message.error(`导入失败: ${(error as Error).message}`)
      } finally {
        setSubmitting(false)
      }
    }
    reader.readAsText(file)
  }

  const uploadCreateProps: UploadProps = {
    name: 'file',
    multiple: false,
    showUploadList: false,
    beforeUpload: (file) => {
      const isMd = file.name.endsWith('.md')
      if (!isMd) {
        message.error('只支持导入 Markdown (.md) 文件')
        return Upload.LIST_IGNORE
      }
      void handleUploadCreate(file as File)
      return false // 阻止自动上传
    }
  }

  const handleDelete = async (skillId: string) => {
    try {
      await removeSkill(skillId)
      message.success('技能知识库已删除')
      void loadSkills()
    } catch (error) {
      message.error(`删除失败: ${(error as Error).message}`)
    }
  }

  const handlePreview = async (skill: SkillItem) => {
    setLoadingKnowledge(true)
    try {
      const data = await listSkillKnowledge(skill.id)
      setKnowledges(data)
      setSelectedSkill(skill)
      setPreviewModalVisible(true)
    } catch (error) {
      message.error(`加载分片数据失败: ${(error as Error).message}`)
    } finally {
      setLoadingKnowledge(false)
    }
  }

  const uploadProps: UploadProps = {
    name: 'file',
    multiple: false,
    showUploadList: false,
    beforeUpload: (file) => {
      const isMd = file.name.endsWith('.md')
      if (!isMd) {
        message.error('只支持导入 Markdown (.md) 文件')
      }
      return isMd || Upload.LIST_IGNORE
    },
    customRequest: async ({ file }) => {
      if (!selectedSkill) return
      
      const reader = new FileReader()
      reader.onload = async (e) => {
        const text = e.target?.result as string
        try {
          setSubmitting(true)
          await importSkillKnowledge(selectedSkill.id, {
            text,
            source: (file as File).name
          })
          message.success(`知识库 ${selectedSkill.name} 导入成功`)
          setImportModalVisible(false)
        } catch (error) {
          message.error(`导入失败: ${(error as Error).message}`)
        } finally {
          setSubmitting(false)
        }
      }
      reader.readAsText(file as File)
    }
  }

  const columns = [
    {
      title: '技能定义',
      dataIndex: 'name',
      key: 'name',
      width: '30%',
      render: (text: string, record: SkillItem) => (
        <Space direction="vertical" size={8} style={{ padding: '8px 0' }}>
          <Typography.Text strong style={{ fontSize: 16, color: token.colorPrimary }}>
            {text}
          </Typography.Text>
          <Space size={4} wrap>
            {record.category && (
              <Tag bordered={false} color="blue" style={{ borderRadius: 4, fontWeight: 500 }}>
                {record.category}
              </Tag>
            )}
            {record.tags && record.tags.map(tag => (
              <Tag key={tag} bordered={false} style={{ borderRadius: 4, background: '#f0f0f0', color: '#666', fontSize: 11 }}>
                {tag}
              </Tag>
            ))}
          </Space>
        </Space>
      )
    },
    {
      title: '业务口径描述',
      dataIndex: 'description',
      key: 'description',
      render: (text: string) => (
        <Typography.Paragraph 
          ellipsis={{ rows: 2, tooltip: text }} 
          style={{ marginBottom: 0, color: token.colorTextSecondary, fontSize: 14, lineHeight: 1.6 }}
        >
          {text || '暂无详细业务口径描述'}
        </Typography.Paragraph>
      )
    },
    {
      title: '元数据信息',
      key: 'info',
      width: 200,
      render: (_: any, record: SkillItem) => (
        <Space direction="vertical" size={6}>
          <Space size={6} style={{ color: token.colorTextTertiary, fontSize: 12 }}>
            <SafetyCertificateOutlined />
            <span>版本: {record.version || '1.0'}</span>
          </Space>
          <Space size={6} style={{ color: token.colorTextTertiary, fontSize: 12 }}>
            <UserOutlined />
            <span>维护者: {record.author || '系统'}</span>
          </Space>
        </Space>
      )
    },
    {
      title: '最近更新',
      dataIndex: 'updated_at',
      key: 'updated_at',
      width: 180,
      render: (date: string) => (
        <Space size={6} style={{ color: token.colorTextTertiary, fontSize: 13 }}>
          <HistoryOutlined />
          <span>{dayjs(date).format('YYYY-MM-DD HH:mm')}</span>
        </Space>
      )
    },
    {
      title: '操作',
      key: 'action',
      width: 150,
      align: 'right' as const,
      render: (_: any, record: SkillItem) => (
        <Space size={8}>
          <Tooltip title="预览向量分片">
            <Button 
              type="text" 
              shape="circle"
              icon={<EyeOutlined style={{ fontSize: 18 }} />} 
              onClick={() => handlePreview(record)}
            />
          </Tooltip>
          <Tooltip title="重新导入文档">
            <Button 
              type="text" 
              shape="circle"
              icon={<CloudUploadOutlined style={{ fontSize: 18 }} />} 
              onClick={() => {
                setSelectedSkill(record)
                setImportModalVisible(true)
              }}
            />
          </Tooltip>
          <Button 
            type="text" 
            danger 
            shape="circle"
            icon={<DeleteOutlined style={{ fontSize: 18 }} />} 
            onClick={() => {
              Modal.confirm({
                title: '确定删除该技能知识库吗？',
                content: '此操作将永久删除该技能及其关联的所有向量知识，不可恢复。',
                okText: '确定删除',
                okButtonProps: { danger: true },
                onOk: () => handleDelete(record.id)
              })
            }}
          />
        </Space>
      )
    }
  ]

  return (
    <div className="skills-page" style={{ 
      padding: '40px 60px', 
      maxWidth: 1600, 
      margin: '0 auto',
      minHeight: '100vh',
      background: '#f8fafc'
    }}>
      <div style={{ 
        marginBottom: 48, 
        display: 'flex', 
        justifyContent: 'space-between', 
        alignItems: 'center',
        background: '#fff',
        padding: '32px 40px',
        borderRadius: 20,
        boxShadow: '0 4px 20px rgba(0,0,0,0.03)',
        border: '1px solid #fff'
      }}>
        <div style={{ flex: 1, paddingRight: 64 }}>
          <Typography.Title level={2} style={{ margin: 0, fontSize: 24, fontWeight: 700, letterSpacing: '-0.2px' }}>
            <BulbOutlined style={{ color: token.colorPrimary, marginRight: 12 }} />
            技能知识库
          </Typography.Title>
          <Typography.Text style={{ fontSize: 14, color: token.colorTextSecondary, marginTop: 8, display: 'block', maxWidth: 720, lineHeight: 1.6 }}>
            沉淀核心业务逻辑与数据计算口径。通过结构化的 Markdown 知识库，让 NovaSQL 能够像业务专家一样理解并查询您的复杂数据。
          </Typography.Text>
        </div>
        <Space size="large">
          <Button 
            size="large"
            icon={<FileMarkdownOutlined />} 
            onClick={() => setSampleModalVisible(true)}
            style={{ borderRadius: 10, height: 48, padding: '0 24px' }}
          >
            规范样例
          </Button>
          <Button 
            size="large" 
            icon={<ReloadOutlined />} 
            onClick={() => void loadSkills()} 
            style={{ borderRadius: 10, height: 48, width: 48 }}
          />
          <Button 
            type="primary" 
            size="large" 
            icon={<PlusOutlined />} 
            onClick={() => setCreateModalVisible(true)}
            style={{ 
              borderRadius: 10, 
              height: 48, 
              padding: '0 28px', 
              fontWeight: 600,
              boxShadow: '0 8px 16px rgba(24, 144, 255, 0.2)'
            }}
          >
            导入技能文档
          </Button>
        </Space>
      </div>

      <Table 
        columns={columns} 
        dataSource={skills} 
        rowKey="id" 
        loading={loading}
        pagination={{ pageSize: 10, hideOnSinglePage: true }}
        locale={{ 
          emptyText: (
            <div style={{ padding: '60px 0' }}>
              <Empty 
                image={Empty.PRESENTED_IMAGE_SIMPLE} 
                description={
                  <Space direction="vertical" size={16}>
                    <Typography.Text type="secondary">暂无业务技能，现在就开始构建您的企业知识库吧</Typography.Text>
                    <Button type="primary" ghost icon={<PlusOutlined />} onClick={() => setCreateModalVisible(true)}>
                      导入第一个文档
                    </Button>
                  </Space>
                } 
              />
            </div>
          )
        }}
        style={{ 
          background: '#fff', 
          borderRadius: 20, 
          boxShadow: '0 10px 30px rgba(0,0,0,0.04)',
          border: '1px solid #f1f5f9',
          overflow: 'hidden'
        }}
      />

      {/* 导入技能 Modal */}
      <Modal
        title={
          <Space size={12} style={{ fontSize: 20, fontWeight: 700 }}>
            <CloudUploadOutlined style={{ color: token.colorPrimary }} />
            <span>导入业务技能文档</span>
          </Space>
        }
        open={createModalVisible}
        onCancel={() => setCreateModalVisible(false)}
        footer={null}
        destroyOnClose
        width={580}
        centered
        bodyStyle={{ padding: '32px 40px' }}
      >
        <div style={{ textAlign: 'center', marginBottom: 32 }}>
          <Typography.Paragraph style={{ color: token.colorTextSecondary, fontSize: 15, lineHeight: 1.8 }}>
            系统将自动从文档头部的 YAML 元数据（Frontmatter）中提取标题、描述和分类。
            请确保您的 Markdown 文件遵循标准规范。
          </Typography.Paragraph>
        </div>
        
        <Upload.Dragger {...uploadCreateProps} disabled={submitting} style={{
          borderRadius: 20,
          background: '#f8fafc',
          border: `2px dashed ${token.colorBorder}`,
          padding: '40px 0'
        }}>
          <p className="ant-upload-drag-icon">
            <CloudUploadOutlined style={{ fontSize: 64, color: token.colorPrimary, opacity: 0.8 }} />
          </p>
          <p className="ant-upload-text" style={{ fontSize: 20, fontWeight: 700, color: token.colorText, marginTop: 16 }}>点击或拖拽文件</p>
          <p className="ant-upload-hint" style={{ padding: '0 40px', marginTop: 12, color: token.colorTextTertiary }}>
            支持 .md 格式，文件内需包含标准的 title 字段
          </p>
        </Upload.Dragger>
        
        <div style={{ marginTop: 40, textAlign: 'center' }}>
          <Button 
            type="link" 
            size="large" 
            icon={<FileMarkdownOutlined />} 
            onClick={() => setSampleModalVisible(true)}
            style={{ fontWeight: 500 }}
          >
            查看标准文档规范样例
          </Button>
        </div>
      </Modal>

      {/* 文档样例 Modal */}
      <Modal
        title={
          <Space size={12} style={{ fontSize: 20, fontWeight: 700 }}>
            <FileMarkdownOutlined style={{ color: '#10b981' }} />
            <span>NovaSQL 技能文档规范</span>
          </Space>
        }
        open={sampleModalVisible}
        onCancel={() => setSampleModalVisible(false)}
        width={800}
        centered
        zIndex={1100}
        footer={[
          <Button key="close" type="primary" size="large" onClick={() => setSampleModalVisible(false)} style={{ borderRadius: 10, padding: '0 32px' }}>
            我已了解
          </Button>
        ]}
        bodyStyle={{ padding: '24px 40px' }}
      >
        <div style={{ 
          marginBottom: 32, 
          padding: '20px 24px', 
          background: '#ecfdf5', 
          border: '1px solid #d1fae5', 
          borderRadius: 12 
        }}>
          <Typography.Text style={{ color: '#065f46', fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 10 }}>
            <InfoCircleOutlined /> 核心要求
          </Typography.Text>
          <Typography.Paragraph style={{ marginBottom: 0, marginTop: 10, color: '#047857', fontSize: 15, lineHeight: 1.8 }}>
            文档顶部必须包含由 <Typography.Text code>---</Typography.Text> 包裹的元数据区。系统通过这些信息进行业务分类、标签管理以及自动化创建，是知识库检索的关键。
          </Typography.Paragraph>
        </div>
        
        <div style={{ 
          background: '#0f172a', 
          padding: '32px', 
          borderRadius: 20, 
          boxShadow: '0 20px 50px rgba(0,0,0,0.3)',
          border: '1px solid #1e293b'
        }}>
          <pre style={{ 
            margin: 0, 
            color: '#94a3b8', 
            fontSize: 14, 
            fontFamily: '"Fira Code", "JetBrains Mono", Menlo, monospace',
            lineHeight: 1.8,
            whiteSpace: 'pre-wrap'
          }}>
            {SKILL_MD_SAMPLE}
          </pre>
        </div>
      </Modal>

      {/* 重新导入 Modal */}
      <Modal
        title={
          <Space size={12} style={{ fontSize: 20, fontWeight: 700 }}>
            <ReloadOutlined style={{ color: token.colorPrimary }} />
            <span>更新文档 - {selectedSkill?.name}</span>
          </Space>
        }
        open={importModalVisible}
        onCancel={() => setImportModalVisible(false)}
        footer={null}
        destroyOnClose
        centered
        bodyStyle={{ padding: '32px 40px' }}
      >
        <div style={{ textAlign: 'center' }}>
          <Typography.Paragraph style={{ color: token.colorTextSecondary, fontSize: 15, marginBottom: 32 }}>
            更新文档将重新生成向量分片并覆盖旧知识，确保业务口径始终保持最新。
          </Typography.Paragraph>
          <Upload.Dragger {...uploadProps} disabled={submitting} style={{ borderRadius: 20, background: '#f8fafc' }}>
            <p className="ant-upload-drag-icon">
              <CloudUploadOutlined style={{ color: token.colorPrimary }} />
            </p>
            <p className="ant-upload-text" style={{ fontSize: 18, fontWeight: 600 }}>选择新版本文件</p>
            <p className="ant-upload-hint">支持 .md 格式</p>
          </Upload.Dragger>
        </div>
      </Modal>

      {/* 分片预览 Modal */}
      <Modal
        title={
          <Space style={{ width: '100%', justifyContent: 'space-between', paddingRight: 24 }}>
            <Space size={12} style={{ fontSize: 20, fontWeight: 700 }}>
              <ReadOutlined style={{ color: token.colorPrimary }} />
              <span>向量知识分片 - {selectedSkill?.name}</span>
            </Space>
            <Tag bordered={false} color="blue" style={{ borderRadius: 20, padding: '4px 16px', fontSize: 13, fontWeight: 600 }}>
              共 {knowledges.length} 个 Chunk
            </Tag>
          </Space>
        }
        open={previewModalVisible}
        onCancel={() => setPreviewModalVisible(false)}
        width={1100}
        footer={[
          <Button key="close" type="primary" size="large" onClick={() => setPreviewModalVisible(false)} style={{ borderRadius: 10, padding: '0 32px' }}>
            关闭预览
          </Button>
        ]}
        destroyOnClose
        centered
        bodyStyle={{ padding: '32px 40px', background: '#f8fafc' }}
      >
        <div style={{ maxHeight: '72vh', overflowY: 'auto', paddingRight: 8 }}>
          {loadingKnowledge ? (
            <div style={{ textAlign: 'center', padding: '100px 0' }}>
              <ReloadOutlined spin style={{ fontSize: 48, color: token.colorPrimary, opacity: 0.6 }} />
              <div style={{ marginTop: 24, color: token.colorTextTertiary, fontSize: 16 }}>正在从分布式向量引擎检索...</div>
            </div>
          ) : (
            <List
              dataSource={knowledges}
              renderItem={(item, index) => (
                <Card 
                  size="small" 
                  style={{ 
                    marginBottom: 28, 
                    borderRadius: 16, 
                    border: '1px solid #e2e8f0', 
                    boxShadow: '0 4px 12px rgba(0,0,0,0.02)',
                    overflow: 'hidden'
                  }}
                  headStyle={{ background: '#fff', borderBottom: '1px solid #f1f5f9', padding: '12px 24px' }}
                  title={
                    <Space style={{ width: '100%', justifyContent: 'space-between' }}>
                      <Space size={8}>
                        <div style={{ width: 8, height: 8, borderRadius: '50%', background: token.colorPrimary }}></div>
                        <Typography.Text strong style={{ fontSize: 14 }}>CHUNK #{index + 1}</Typography.Text>
                      </Space>
                      <Typography.Text style={{ fontSize: 11, fontFamily: 'monospace', color: token.colorTextTertiary }}>
                        {item.id}
                      </Typography.Text>
                    </Space>
                  }
                >
                  <div style={{ padding: '12px 8px' }}>
                    <div style={{ marginBottom: 24 }}>
                      <div style={{ fontSize: 13, fontWeight: 700, color: token.colorTextTertiary, marginBottom: 12, display: 'flex', alignItems: 'center', gap: 8 }}>
                        <ReadOutlined /> 知识内容
                      </div>
                      <div style={{ 
                        padding: '20px 24px', 
                        background: '#fff', 
                        borderRadius: 12, 
                        border: '1px solid #f1f5f9',
                        whiteSpace: 'pre-wrap',
                        fontSize: 15,
                        lineHeight: 1.8,
                        color: '#334155'
                      }}>
                        {item.content}
                      </div>
                    </div>
                    
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 700, color: token.colorTextTertiary, marginBottom: 12, display: 'flex', alignItems: 'center', gap: 8 }}>
                        <InfoCircleOutlined /> 语义元数据
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                        {Object.entries(item.metadata).map(([key, value]) => (
                          <Tag key={key} bordered={false} style={{ 
                            background: '#f1f5f9', 
                            color: '#475569',
                            borderRadius: 6,
                            padding: '4px 12px',
                            margin: 0,
                            fontSize: 12
                          }}>
                            <span style={{ fontWeight: 600, marginRight: 6 }}>{key}:</span>
                            {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                          </Tag>
                        ))}
                      </div>
                    </div>
                  </div>
                </Card>
              )}
            />
          )}
        </div>
      </Modal>
    </div>
  )
}

