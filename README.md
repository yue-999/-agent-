# Django用户管理系统

这是一个基于Django的用户管理系统，包含完整的用户认证、注册、信息管理等功能。

## 项目结构

```
DjangoProject/
├── DjangoProject/          # 项目配置
│   ├── settings.py        # 项目设置
│   └── urls.py           # 主URL配置
├── index/                 # 主应用
│   ├── pojo/             # 数据模型层
│   │   ├── userModels.py # 用户模型
│   │   └── serializers.py # 序列化器
│   ├── service/          # 业务逻辑层
│   │   └── userService.py # 用户服务
│   ├── controller/       # 控制器层
│   │   └── userController.py # 用户控制器
│   ├── mapper/           # 数据访问层
│   │   └── user.py       # 用户数据访问
│   └── url/              # URL配置
│       └── urls.py       # 应用URL配置
└── manage.py             # Django管理脚本
```

## 用户模型 (CustomUser)

### 字段说明

| 字段名 | 类型 | 长度 | 说明 | 约束 |
|--------|------|------|------|------|
| id | bigint | - | 主键 | 自增 |
| username | varchar | 50 | 用户名 | 非空，唯一 |
| password | varchar | 255 | 密码 | 非空 |
| email | varchar | 100 | 邮箱 | 可空 |
| status | tinyint | - | 状态 | 1-启用, 0-禁用 |
| usci | varchar | 255 | 统一社会信用代码 | 可空 |
| business_license | varchar | 255 | 营业执照 | 可空 |
| created_at | timestamp | - | 创建时间 | 自动生成 |
| updated_at | timestamp | - | 更新时间 | 自动更新 |

### 特性

- 继承自Django的AbstractUser
- 支持JWT认证
- 包含完整的CRUD操作
- 支持软删除（状态管理）
- 自动时间戳管理

## API接口

### 认证相关

#### 用户登录
```
POST /api/user/login/
Content-Type: application/json

{
    "username": "用户名",
    "password": "密码"
}
```

#### 用户注册
```
POST /api/user/register/
Content-Type: application/json

{
    "username": "用户名",
    "password": "密码",
    "password_confirm": "确认密码",
    "email": "邮箱",
    "usci": "统一社会信用代码",
    "business_license": "营业执照"
}
```

### 用户信息管理

#### 获取当前用户信息
```
GET /api/user/info/
Authorization: Bearer <token>
```

#### 更新用户信息
```
PUT /api/user/update/
Authorization: Bearer <token>
Content-Type: application/json

{
    "email": "新邮箱",
    "usci": "新统一社会信用代码",
    "business_license": "新营业执照"
}
```

#### 修改密码
```
POST /api/user/change-password/
Authorization: Bearer <token>
Content-Type: application/json

{
    "old_password": "原密码",
    "new_password": "新密码",
    "new_password_confirm": "确认新密码"
}
```

### 用户管理（管理员功能）

#### 获取所有用户
```
GET /api/users/?status=1
Authorization: Bearer <token>
```

#### 根据ID获取用户
```
GET /api/users/{user_id}/
Authorization: Bearer <token>
```

#### 更新用户状态
```
PUT /api/users/{user_id}/status/
Authorization: Bearer <token>
Content-Type: application/json

{
    "status": 0  // 0-禁用, 1-启用
}
```

#### 删除用户（软删除）
```
DELETE /api/users/{user_id}/delete/
Authorization: Bearer <token>
```

## 安装和运行

1. 安装依赖
```bash
pip install -r requirements.txt
```

2. 配置数据库
在 `DjangoProject/settings.py` 中配置数据库连接信息

3. 生成数据库迁移
```bash
python manage.py makemigrations
python manage.py migrate
```

4. 创建超级用户
```bash
python manage.py createsuperuser
```

5. 运行开发服务器
```bash
python manage.py runserver
```

## 使用示例

### 创建用户

```python
from user.index.pojo.userModels import CustomUser

# 创建用户
user = CustomUser.objects.create_user(
    username='testuser',
    email='test@example.com',
    password='password123',
    usci='123456789012345678',
    business_license='license123'
)
```

### 查询用户
```python
# 根据用户名查询
user = CustomUser.objects.filter(username='testuser').first()

# 查询启用状态的用户
active_users = CustomUser.objects.filter(status=1)

# 检查用户是否启用
if user.is_active_user:
    print("用户已启用")
```

## 注意事项

1. 确保数据库表结构与模型字段匹配
2. 密码会自动进行哈希处理
3. 用户名和邮箱具有唯一性约束
4. 状态字段用于软删除，不会真正删除数据
5. 时间戳字段会自动管理

## 扩展功能

- 可以添加更多的用户字段
- 可以实现用户角色和权限管理
- 可以添加用户头像等文件上传功能
- 可以实现用户登录日志记录
