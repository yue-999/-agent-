## 用户服务 API 文档

- 基础地址: `http://z329d39e.natappfree.cc`
- 认证方式: Bearer Token（JWT）
- 返回格式: `application/json`
- 统一返回体:
  - 成功: `{ "code": 200, "message": "OK", "data": <payload> }`
  - 失败: `{ "code": <4xx|5xx>, "message": "错误描述" }`

### 获取 Token（登录）
- 方法/路径: POST `/user/login/`
- 认证: 无
- 请求体:
```json
{
  "username": "13000000000",
  "password": "123456"
}
```
- 响应示例:
```json
{
  "code": 200,
  "message": "登录成功",
  "data": {
    "user": {
      "id": 1,
      "username": "13000000000",
      "email": null,
      "status": 1,
      "usci": null,
      "business_license": null,
      "created_at": "2025-08-20T13:17:48Z",
      "updated_at": "2025-08-20T13:49:11Z"
    },
    "access_token": "<JWT>",
    "refresh_token": "<JWT>"
  }
}
```

### 注册
- 方法/路径: POST `/user/register/`
- 认证: 无
- 请求体:
```json
{
  "username": "testuser",
  "password": "password123",
  "password_confirm": "password123",
  "email": "test@example.com",
  "usci": "913xxxxxxxx",
  "business_license": "xxxx"
}
```
- 响应: `201 Created`，`data` 为用户基本信息

### 获取当前用户信息
- 方法/路径: GET `/user/info/`
- 认证: 需要
- 请求头: `Authorization: Bearer <access_token>`
- 响应: `data` 为用户信息

### 更新当前用户信息
- 方法/路径: PUT `/user/update/`
- 认证: 需要
- 请求头: `Authorization: Bearer <access_token>`
- 请求体(任意字段可选):
```json
{
  "email": "new@example.com",
  "status": 1,
  "usci": "913xxxxxxxx",
  "business_license": "xxxx"
}
```

### 修改密码
- 方法/路径: POST `/user/change-password/`
- 认证: 需要
- 请求头: `Authorization: Bearer <access_token>`
- 请求体:
```json
{
  "old_password": "123456",
  "new_password": "password123",
  "new_password_confirm": "password123"
}
```

### 获取用户列表（管理员功能）
- 方法/路径: GET `/users/`
- 认证: 需要
- 查询参数: `status` 可选，`0|1`
- 响应: `data` 为用户数组

### 按 ID 获取用户（管理员功能）
- 方法/路径: GET `/users/{user_id}/`
- 认证: 需要
- 路径参数: `user_id` 用户ID

### 更新用户状态（管理员功能）
- 方法/路径: PUT `/users/{user_id}/status/`
- 认证: 需要
- 请求体:
```json
{ "status": 0 }
```

### 软删除用户（管理员功能）
- 方法/路径: DELETE `/users/{user_id}/delete/`
- 认证: 需要

---

### 字段说明（User）
- `id`: bigint 主键
- `username`: varchar(50)
- `password`: varchar(255)（仅入库，不在响应中返回）
- `email`: varchar(100)
- `status`: tinyint，1-启用，0-禁用
- `usci`: varchar(255)
- `business_license`: varchar(255)
- `created_at`/`updated_at`: 时间戳

### 使用说明
- 登录成功后，请将 `access_token` 放入请求头: `Authorization: Bearer <access_token>`
- `refresh_token` 仅用于刷新 `access_token`（当前文档未提供刷新接口，如需可后续补充）
- 所有路径均以 `/` 结尾，例如 `/user/info/`。
