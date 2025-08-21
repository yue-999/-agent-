from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from user.index.decorators.permission_decorators import require_permission, require_role, get_user_permissions, get_user_roles
from user.index.pojo.permissionModels import Role, Permission, ApiResource, UserRole


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_permission('查看个人信息')
def get_current_user_permissions(request):
    """获取当前用户的所有权限"""
    try:
        user = request.user
        permissions = get_user_permissions(user)
        roles = get_user_roles(user)
        
        return Response({
            "code": 200,
            "message": "获取成功",
            "data": {
                "permissions": permissions,
                "roles": roles
            }
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_role('admin')
def get_all_roles(request):
    """获取所有角色（管理员功能）"""
    try:
        roles = Role.objects.filter(status=1)
        roles_data = []
        
        for role in roles:
            roles_data.append({
                'id': role.id,
                'name': role.name,
                'description': role.description,
                'status': role.status,
                'created_at': role.created_at,
                'updated_at': role.updated_at
            })
        
        return Response({
            "code": 200,
            "message": "获取成功",
            "data": roles_data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_role('admin')
def get_all_permissions(request):
    """获取所有权限（管理员功能）"""
    try:
        permissions = Permission.objects.filter(status=1)
        permissions_data = []
        
        for permission in permissions:
            permissions_data.append({
                'id': permission.id,
                'name': permission.name,
                'description': permission.description,
                'type': permission.type,
                'status': permission.status,
                'api_path': permission.api_path,
                'http_method': permission.http_method,
                'is_public': permission.is_public,
                'created_at': permission.created_at,
                'updated_at': permission.updated_at
            })
        
        return Response({
            "code": 200,
            "message": "获取成功",
            "data": permissions_data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_role('admin')
def get_all_api_resources(request):
    """获取所有API资源（管理员功能）"""
    try:
        resources = ApiResource.objects.filter(status=1)
        resources_data = []
        
        for resource in resources:
            resources_data.append({
                'id': resource.id,
                'name': resource.name,
                'code': resource.code,
                'api_path': resource.api_path,
                'http_method': resource.http_method,
                'description': resource.description,
                'category': resource.category,
                'status': resource.status,
                'is_public': resource.is_public,
                'created_at': resource.created_at,
                'updated_at': resource.updated_at
            })
        
        return Response({
            "code": 200,
            "message": "获取成功",
            "data": resources_data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_role('admin')
def get_user_role_info(request, user_id):
    """获取指定用户的角色信息（管理员功能）"""
    try:
        user_roles = UserRole.objects.filter(user_id=user_id)
        roles_data = []
        
        for user_role in user_roles:
            try:
                role = Role.objects.get(id=user_role.role_id)
                roles_data.append({
                    'role_id': role.id,
                    'role_name': role.name,
                    'role_description': role.description,
                    'assigned_at': user_role.created_at
                })
            except Role.DoesNotExist:
                continue
        
        return Response({
            "code": 200,
            "message": "获取成功",
            "data": {
                'user_id': user_id,
                'roles': roles_data
            }
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@require_role('admin')
def assign_role_to_user(request):
    """为用户分配角色（管理员功能）"""
    try:
        user_id = request.data.get('user_id')
        role_id = request.data.get('role_id')
        
        if not user_id or not role_id:
            return Response({
                "code": 400,
                "message": "用户ID和角色ID不能为空"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # 检查角色是否存在
        try:
            role = Role.objects.get(id=role_id, status=1)
        except Role.DoesNotExist:
            return Response({
                "code": 400,
                "message": "指定的角色不存在或已禁用"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # 创建用户角色关联
        user_role, created = UserRole.objects.get_or_create(
            user_id=user_id,
            role_id=role_id
        )
        
        if created:
            message = "角色分配成功"
        else:
            message = "用户已拥有该角色"
        
        return Response({
            "code": 200,
            "message": message,
            "data": {
                'user_id': user_id,
                'role_id': role_id,
                'role_name': role.name
            }
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
