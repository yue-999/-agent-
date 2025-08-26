# 导入用户模型
from .pojo.userModels import CustomUser

# 导入权限相关模型
from .pojo.permissionModels import Role, Permission, ApiResource, RolePermission, PermissionResource, UserRole
from .pojo.agent import AgentCatalog, SessionApiHistory, AgentUsage
from .pojo.history import ApiCallHistory

# 为了Django admin能够正确识别模型，我们需要在这里重新声明
__all__ = [
    'CustomUser', 
    'Role', 
    'Permission', 
    'ApiResource', 
    'RolePermission', 
    'PermissionResource', 
    'UserRole',
    'AgentCatalog', 'SessionApiHistory', 'AgentUsage',
    'ApiCallHistory'
]
