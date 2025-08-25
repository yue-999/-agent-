## 合同对话相关接口（前端对接）

- 基础前缀：`/contract/`
- 统一返回：JSON 或 SSE（`text/event-stream`）
- 认证：未特别说明则“公开”；如有网关需按项目登录态配置

---

### 会话时间查询（调试/可选）

- 路径：`GET /contract/get/time/`
- 认证：公开
- 入参（Query Params）
  - `user_id`（string，可选）：未登录场景用于筛选（与创建分析时一致，如 `anonymous`）
- 响应（JSON）
```json
{
  "at": ["2025-08-25T07:10:55Z"],
  "cp": ["2025-08-25T07:18:06Z"],
  "up": ["2025-08-25T07:10:55Z"]
}
```
- 说明：以上为数据库 UTC 时间；前端展示请本地化到北京时间。

---

### 高级合同分析（流式 SSE）

- 路径：`POST /contract/advanced-analysis/stream/`
- 认证：公开
- 请求（multipart/form-data）
  - `contract_file`（file，必填）：PDF 文件
  - `user_id`（string，可选）：未登录时的用户标识（若不传，后端使用 `anonymous`）
  - Query：`merge`（string，可选）：`off|0|false|no` 表示禁用风险合并
- 响应：SSE 事件流，事件类型如下：
  - `message`：过程提示（字符串）
  - `risk_think`：模型思考内容的增量（字符串，逐片段）
  - `preview` / `preview_continue`：预览结果（字符串，内容为 JSON 片段）
  - `suggestion`：针对单条风险的建议增量（JSON 字符串，如 `{ "index": 0, "suggestion": "..." }`）
  - `result`：最终结果（字符串，内容为 JSON）
  - `result_end`：固定为 `"true"`

- 关键负载（`preview`/`result` 的 JSON 结构范例）
```json
{
  "code": 200,
  "message": "高级合同分析完成",
  "data": { "risks": [ { "page": 1, "level": "low|medium|high", "desc": "...", "text": "...", "suggestion": "..." } ] },
  "session_id": "<uuid>"
}
```

- cURL 示例
```bash
curl -N -X POST "http://<host>/contract/advanced-analysis/stream/?merge=on" \
  -H "Accept: text/event-stream" \
  -F "contract_file=@/path/to/file.pdf" \
  -F "user_id=anonymous"
```

- 前端消费要点
  - 使用 EventSource 或 fetch + ReadableStream 解析 `event:`/`data:`
  - 反向代理需关闭缓冲（如 Nginx `proxy_buffering off;`）
  - 拿到 `session_id` 后，保存以便“继续对话”接口使用

---

### 继续对话（基于会话，流式 SSE）

- 路径：`POST /contract/chat/stream/`
- 认证：公开
- 请求（可 JSON 或 form-urlencoded/multipart）
  - `session_id`（string，必填）：来自高级分析 `result`/`preview` 的 `session_id`
  - `message`（string，必填）：用户本轮提问
- 响应：SSE 事件流
  - `message`：开始/提示（字符串）
  - `chat`：AI 回复的增量内容（字符串，逐片段）
  - `result`：最终整段回复（字符串，内容为 JSON）

- `result` 事件负载示例
```json
{
  "code": 200,
  "message": "对话完成",
  "data": { "content": "AI整段回复", "session_id": "<uuid>" }
}
```

- cURL 示例
```bash
curl -N -X POST "http://<host>/contract/chat/stream/" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"<uuid>","message":"请解释第5页付款条款"}'
```

---

### 错误返回（通用）

```json
{ "code": 400|404|500, "message": "错误信息" }
```

---

### 注意事项

- 时间均以 UTC 存库；前端展示请本地化。
- SSE 流式在代理层需关闭缓冲；浏览器需按 SSE 规范解析；服务端会发送起始填充以触发实时刷新。
- `session_id` 为会话唯一标识，前端需缓存并传递给“继续对话”接口。


