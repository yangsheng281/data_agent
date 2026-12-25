# web

## 前端说明

当前前端为独立部署项目，技术栈如下：

- React 19
- TypeScript
- Vite
- Ant Design
- React Router
- Axios

## 页面功能

- 登录/注册页面
- Text2SQL 对话页面
- 元数据配置管理页面
- 亮色/深色主题切换
- 路由权限守卫

## 启动命令

```bash
npm install
npm run dev
```

## 生产构建

```bash
npm run build
```

## 后端联调

默认通过 Vite 代理将 `/api` 请求转发到：

```text
http://127.0.0.1:8000
```

如需自定义后端地址，可配置：

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000
```
