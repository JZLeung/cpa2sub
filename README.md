# CPA ↔ Sub2API 账号转换工具

纯前端 Web 工具，在浏览器中完成 cliProxyAPI 与 sub2api 账号文件格式的双向转换。所有处理均在本地完成，文件不会上传到任何服务器。

## 功能特性

- **双向转换**：cliProxyAPI → sub2api 合并，sub2api → cliProxyAPI 拆分
- **智能检测**：自动识别上传文件的格式类型
- **拖拽上传**：支持拖拽或点击选择 JSON 文件
- **批量处理**：可同时选择多个 cliProxyAPI 文件批量转换
- **ZIP 下载**：sub2api → cliProxyAPI 拆分后支持一键打包下载
- **转换选项**：可配置平台、账户类型、并发数、优先级等参数

## 两种格式说明

| 格式 | 结构 | 特点 |
|------|------|------|
| **cliProxyAPI** | 扁平单文件 | 每个账号一个 JSON 文件，所有字段平铺在顶层 |
| **sub2api** | 结构化多账户 | 单个 JSON 文件包含多个账户，字段分组存储于 `credentials` 和 `extra` 中 |

## 使用方法

1. 打开网页
2. 点击上传区域或拖拽 JSON 文件到页面
3. 工具自动检测文件格式并显示转换方向
4. 根据需要调整转换选项（仅 cpa → sub2api 方向）
5. 点击「开始转换」
6. 下载转换结果

## 开发

```bash
# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 构建
npm run build

# 预览构建结果
npm run preview
```

## 技术栈

- Vite + TypeScript
- JSZip（用于拆分结果的 ZIP 打包下载）
- 纯前端，零服务端依赖

## 字段映射表

### 核心字段映射（credentials）

| cliProxyAPI | sub2api | 说明 |
|-------------|---------|------|
| `access_token` | `credentials.access_token` | 访问令牌 |
| `id_token` | `credentials.id_token` | ID 令牌 |
| `refresh_token` | `credentials.refresh_token` | 刷新令牌 |
| `account_id` | `credentials.chatgpt_account_id` | 账户 ID |
| `email` | `credentials.email` | 邮箱地址 |
| `expired` | `credentials.expires_at` | 过期时间（ISO ↔ Unix 时间戳） |

### 扩展字段（extra）

以下 cliProxyAPI 字段转换时存入 `extra` 对象：

`password`, `source`, `type`, `disabled`, `mailbox`, `mail_provider`, `health_status`, `backup_written`, `cpa_sync_status`, `created_at`, `last_cpa_sync_at`, `last_cpa_sync_error`, `last_probe_at`, `last_probe_detail`, `last_probe_result`, `last_probe_status_code`, `last_refresh`

## 注意事项

1. **apikey 类型跳过**：sub2api → cliProxyAPI 转换时，仅处理 `type=oauth` 的账户
2. **时间格式转换**：`expired`（ISO 8601）与 `expires_at`（Unix 时间戳）互转
3. **文件名生成**：邮箱地址中的非法字符会被替换为下划线，无邮箱时使用 `account_{序号}.json`
4. **cpa → sub2api 默认值**：`concurrency=3`、`priority=50`、`rate_multiplier=1`、`auto_pause_on_expired=true`
