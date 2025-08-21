from functools import wraps
from django.http import JsonResponse
from rest_framework import status
from user.index.pojo.permissionModels import UserRole, RolePermission


def require_permission(permission_code):
    """
    权限验证装饰器
    用法: @require_permission('user:manage')
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            # 检查用户是否有指定权限
            if not has_permission(request.user, permission_code):
                return JsonResponse({
                    'code': 403,
                    'message': f'没有权限执行此操作: {permission_code}'
                }, status=status.HTTP_403_FORBIDDEN)
            
            return view_func(request, *args, **kwargs)
        return wrapped_view
    return decorator


def require_role(role_name):
    """
    角色验证装饰器
    用法: @require_role('admin')
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            # 检查用户是否有指定角色
            if not has_role(request.user, role_name):
                return JsonResponse({
                    'code': 403,
                    'message': f'需要角色权限: {role_name}'
                }, status=status.HTTP_403_FORBIDDEN)
            
            return view_func(request, *args, **kwargs)
        return wrapped_view
    return decorator


def has_permission(user, permission_code):
    """
    检查用户是否有指定权限
    """
    if not user or not user.is_authenticated:
        return False
    
    try:
        # 获取用户的所有角色
        user_roles = UserRole.objects.filter(user_id=user.id)
        
        # 检查是否有超级管理员权限
        for user_role in user_roles:
            if user_role.role_id == 1:  # 超级管理员角色ID
                return True
        
        # 检查具体权限
        for user_role in user_roles:
            role = user_role.role_id
            if role == 1:  # 超级管理员
                return True
            
            # 检查角色是否有指定权限
            role_permission = RolePermission.objects.filter(
                role_id=role,
                permission__name=permission_code,  # 使用权限名称而不是代码
                permission__status=1
            ).first()
            
            if role_permission:
                return True
        
        return False
        
    except Exception as e:
        print(f"权限检查异常: {e}")
        return False


def has_role(user, role_name):
    """
    检查用户是否有指定角色
    """
    if not user or not user.is_authenticated:
        return False
    
    try:
        # 获取用户的所有角色
        user_roles = UserRole.objects.filter(user_id=user.id)
        
        for user_role in user_roles:
            if user_role.role_id == 1:  # 超级管理员拥有所有角色
                return True
            
            # 检查具体角色
            if user_role.role_id == get_role_id_by_name(role_name):
                return True
        
        return False
        
    except Exception as e:
        print(f"角色检查异常: {e}")
        return False


def get_role_id_by_name(role_name):
    """
    根据角色名称获取角色ID
    """
    role_mapping = {
        'super_admin': 1,
        'admin': 2,
        'user_manager': 3,
        'normal_user': 4,
        'guest': 5
    }
    return role_mapping.get(role_name)


def get_user_permissions(user):
    """
    获取用户的所有权限
    """
    if not user or not user.is_authenticated:
        return []
    
    try:
        permissions = set()
        user_roles = UserRole.objects.filter(user_id=user.id)
        
        for user_role in user_roles:
            role_permissions = RolePermission.objects.filter(
                role_id=user_role.role_id
            ).select_related('permission')
            
            for role_perm in role_permissions:
                if role_perm.permission.status == 1:
                    permissions.add(role_perm.permission.name)
        
        return list(permissions)
        
    except Exception as e:
        print(f"获取用户权限异常: {e}")
        return []


def get_user_roles(user):
    """
    获取用户的所有角色
    """
    if not user or not user.is_authenticated:
        return []
    
    try:
        roles = []
        user_roles = UserRole.objects.filter(user_id=user.id)
        
        for user_role in user_roles:
            roles.append(user_role.role_id)
        
        return roles
        
    except Exception as e:
        print(f"获取用户角色异常: {e}")
        return []
