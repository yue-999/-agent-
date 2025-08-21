# ContractAgent 权限控制配置指南

## 概述

ContractAgent应用已经集成了与index应用相同的权限控制体系，确保合同分析功能的安全性。

## 权限体系架构

### 1. 权限控制层次

```
用户认证 (JWT Token)
    ↓
权限中间件 (PermissionMiddleware)
    ↓
权限装饰器 (@require_permission, @require_role)
    ↓
业务逻辑 (ContractAgent服务)
```

### 2. 权限类型

#### 基础权限
- **合同分析**: 允许用户进行基础合同风险分析
- **查看分析历史**: 允许用户查看自己的分析历史

#### 高级权限
- **高级合同分析**: 允许使用AI模型进行深度分析（需要管理员角色）
- **查看分析统计**: 允许查看所有用户的分析统计（需要管理员角色）

## 配置步骤

### 1. 初始化权限数据

运行以下命令初始化ContractAgent的权限数据：

```bash
python manage.py init_contract_permissions
```

### 2. 为用户分配权限

#### 方法一：通过管理命令

```bash
python manage.py assign_user_roles
```

#### 方法二：通过API接口

```http
POST /permissions/assign-role/
Content-Type: application/json
Authorization: Bearer <your_token>

{
    "user_id": 1,
    "role_id": 2
}
```

### 3. 权限验证流程

1. **用户登录** → 获取JWT Token
2. **访问ContractAgent接口** → 中间件验证Token
3. **权限装饰器检查** → 验证用户权限
4. **执行业务逻辑** → 合同分析处理

## API接口说明

### 基础合同分析

```http
POST /contract/analyze/
Content-Type: multipart/form-data
Authorization: Bearer <your_token>

Form Data:
- contract_file: PDF文件
```

**权限要求**: `合同分析`

### 高级合同分析

```http
POST /contract/advanced-analysis/
Content-Type: multipart/form-data
Authorization: Bearer <your_token>

Form Data:
- contract_file: PDF文件
```

**权限要求**: `合同分析` + `管理员角色`

### 查看分析历史

```http
GET /contract/history/
Authorization: Bearer <your_token>
```

**权限要求**: `查看分析历史`

### 查看分析统计

```http
GET /contract/statistics/
Authorization: Bearer <your_token>
```

**权限要求**: `管理员角色`

## 权限配置示例

### 为普通用户配置权限

```python
# 在Django shell中执行
from user.index.pojo.permissionModels import Permission, UserRole, RolePermission
from user.index.pojo.userModels import CustomUser

# 获取用户和权限
user = CustomUser.objects.get(username='normal_user')
contract_analyze_perm = Permission.objects.get(name='合同分析')
history_perm = Permission.objects.get(name='查看分析历史')

# 为用户角色分配权限
user_role = UserRole.objects.get(user_id=user.id)
RolePermission.objects.get_or_create(
    role_id=user_role.role_id,
    permission=contract_analyze_perm
)
RolePermission.objects.get_or_create(
    role_id=user_role.role_id,
    permission=history_perm
)
```

### 为管理员配置权限

```python
# 管理员自动拥有所有权限，无需额外配置
# 或者可以明确分配所有ContractAgent权限
admin_role_id = 2  # 管理员角色ID
contract_permissions = Permission.objects.filter(
    name__in=['合同分析', '高级合同分析', '查看分析历史', '查看分析统计']
)

for perm in contract_permissions:
    RolePermission.objects.get_or_create(
        role_id=admin_role_id,
        permission=perm
    )
```

## 安全考虑

### 1. 文件上传安全

- 只允许PDF格式文件
- 文件大小限制
- 临时文件自动清理
- 文件内容验证

### 2. 权限验证

- JWT Token验证
- 权限级别检查
- 角色验证
- API访问频率限制

### 3. 数据隔离

- 用户只能查看自己的分析历史
- 管理员可以查看统计信息
- 敏感数据加密存储

## 故障排除

### 常见问题

1. **权限不足错误 (403)**
   - 检查用户是否已分配相应权限
   - 确认JWT Token有效
   - 验证角色配置

2. **认证失败错误 (401)**
   - 检查Authorization头部格式
   - 确认Token未过期
   - 验证用户状态

3. **文件上传失败**
   - 检查文件格式是否为PDF
   - 确认文件大小在限制范围内
   - 验证临时目录权限

### 调试方法

1. **查看用户权限**
```http
GET /permissions/current-user/
Authorization: Bearer <your_token>
```

2. **检查权限配置**
```python
# Django shell
from user.index.decorators.permission_decorators import get_user_permissions
user = CustomUser.objects.get(username='your_username')
permissions = get_user_permissions(user)
print(permissions)
```

## 扩展建议

### 1. 添加新的权限

1. 在`init_contract_permissions.py`中添加新权限定义
2. 重新运行初始化命令
3. 为用户分配新权限

### 2. 自定义权限逻辑

可以在`permission_decorators.py`中添加自定义权限检查逻辑：

```python
def require_contract_permission(permission_code):
    """合同分析专用权限装饰器"""
    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            # 自定义权限检查逻辑
            if not has_contract_permission(request.user, permission_code):
                return JsonResponse({
                    'code': 403,
                    'message': '没有合同分析权限'
                }, status=403)
            return view_func(request, *args, **kwargs)
        return wrapped_view
    return decorator
```

### 3. 权限缓存优化

对于频繁的权限检查，可以考虑添加Redis缓存：

```python
import redis
from django.conf import settings

redis_client = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=settings.REDIS_DB
)

def get_cached_user_permissions(user_id):
    """获取缓存的用户权限"""
    cache_key = f"user_permissions:{user_id}"
    cached = redis_client.get(cache_key)
    if cached:
        return json.loads(cached)
    
    # 从数据库获取并缓存
    permissions = get_user_permissions_from_db(user_id)
    redis_client.setex(cache_key, 3600, json.dumps(permissions))
    return permissions
```
