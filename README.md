# Django 公司管理系统

这是一个使用 Django 框架构建的公司管理系统，展示了如何使用 Django ORM 替代原始 SQL 查询。

## 功能特性

- 🏢 公司信息管理（增删改查）
- 🏗️ 部门管理
- 🔍 公司搜索功能
- 📊 Django Admin 后台管理
- 🌐 RESTful API 接口
- 💻 现代化的 Web 界面

## 技术栈

- **后端**: Django 5.2.5
- **数据库**: MySQL
- **前端**: HTML5 + CSS3 + JavaScript
- **ORM**: Django ORM

## 安装和设置

### 1. 环境要求

- Python 3.8+
- MySQL 5.7+
- pip

### 2. 安装依赖

```bash
# 激活虚拟环境（如果有）
# .venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac

# 安装依赖
pip install django mysqlclient
```

### 3. 数据库配置

确保您的 MySQL 数据库已经创建：

```sql
CREATE DATABASE company_info_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 4. 数据库迁移

```bash
# 创建迁移文件
python manage.py makemigrations

# 执行迁移
python manage.py migrate
```

### 5. 创建超级用户

```bash
python manage.py createsuperuser
```

### 6. 运行开发服务器

```bash
python manage.py runserver
```

## 使用说明

### 访问地址

- **主页**: http://127.0.0.1:8000/
- **管理后台**: http://127.0.0.1:8000/admin/
- **API 接口**: http://127.0.0.1:8000/companies/

### API 接口

#### 获取所有公司
```
GET /companies/
```

#### 获取特定公司详情
```
GET /companies/{id}/
```

#### 创建新公司
```
POST /companies/create/
Content-Type: application/json

{
    "name": "示例公司",
    "description": "这是一个示例公司",
    "industry": "科技",
    "employee_count": 100,
    "address": "北京市朝阳区",
    "phone": "010-12345678",
    "email": "info@example.com"
}
```

#### 搜索公司
```
GET /companies/search/?q=关键词&industry=行业
```

## 模型结构

### Company 模型
- `name`: 公司名称
- `description`: 公司描述
- `address`: 公司地址
- `phone`: 联系电话
- `email`: 邮箱地址
- `website`: 公司网站
- `industry`: 所属行业
- `founded_date`: 成立日期
- `employee_count`: 员工数量
- `revenue`: 年收入
- `is_active`: 是否活跃
- `created_at`: 创建时间
- `updated_at`: 更新时间

### Department 模型
- `company`: 所属公司（外键）
- `name`: 部门名称
- `description`: 部门描述
- `manager`: 部门经理
- `created_at`: 创建时间

## 与原始 SQL 的区别

### 之前的方式（不推荐）
```python
from django.db import connection

def mysql_connect():
    with connection.cursor() as cursor:
        cursor.execute("select * from companies")
```

### 现在的方式（推荐）
```python
from .models import Company

# 获取所有公司
companies = Company.objects.all()

# 按条件筛选
tech_companies = Company.objects.filter(industry='科技', is_active=True)

# 创建新公司
new_company = Company.objects.create(
    name='新公司',
    industry='互联网'
)
```

## 优势

1. **类型安全**: Django ORM 提供类型检查和验证
2. **SQL 注入防护**: 自动处理 SQL 注入攻击
3. **数据库无关性**: 可以轻松切换数据库后端
4. **代码可读性**: 更清晰、更易维护的代码
5. **性能优化**: 自动查询优化和缓存
6. **迁移管理**: 自动数据库结构管理

## 故障排除

### 常见问题

1. **数据库连接失败**
   - 检查 MySQL 服务是否运行
   - 验证数据库连接参数
   - 确保数据库用户有足够权限

2. **迁移失败**
   - 删除 `migrations` 文件夹（除了 `__init__.py`）
   - 重新运行 `makemigrations` 和 `migrate`

3. **模板不显示**
   - 检查 `TEMPLATES` 设置中的路径
   - 确保模板文件在正确位置

## 贡献

欢迎提交 Issue 和 Pull Request！

## 许可证

MIT License
