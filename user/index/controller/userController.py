from django.http import JsonResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from user.ContractAgent.service.agent_service import ContractAgent
from user.index.pojo.agent import AgentUsage
from user.index.service.userService import UserService
from user.index.mapper.user import UserMapper
from user.index.pojo.serializers import (
    UserSerializer, UserCreateSerializer, UserUpdateSerializer, 
    UserPasswordChangeSerializer
)
from user.index.decorators.permission_decorators import (
    require_permission,
    require_role,
    get_user_permissions,
    get_user_roles,
)


@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    """用户登录"""
    try:
        username = request.data.get('username')
        password = request.data.get('password')
        
        if not username or not password:
            return Response({
                "code": 400,
                "message": "用户名和密码不能为空"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        user_service = UserService(UserMapper())
        user = user_service.login(username, password)
        
        if user:
            # 生成JWT token
            refresh = RefreshToken.for_user(user)
            # 返回当前用户权限与角色，便于前端在登录后立即进行权限控制
            permissions = get_user_permissions(user)
            roles = get_user_roles(user)
            return Response({
                "code": 200,
                "message": "登录成功",
                "data": {
                    "user": UserSerializer(user).data,
                    "access_token": str(refresh.access_token),
                    "refresh_token": str(refresh),
                    "permissions": permissions,
                    "roles": roles
                }
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                "code": 401,
                "message": "用户名或密码错误"
            }, status=status.HTTP_401_UNAUTHORIZED)
            
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([AllowAny])
def register(request):
    """用户注册"""
    try:
        serializer = UserCreateSerializer(data=request.data)
        if serializer.is_valid():
            user_service = UserService(UserMapper())
            user = user_service.create_user(serializer.validated_data)
            
            return Response({
                "code": 200,
                "message": "注册成功",
                "data": UserSerializer(user).data
            }, status=status.HTTP_201_CREATED)
        else:
            return Response({
                "code": 400,
                "message": "数据验证失败",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
            
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_permission('查看个人信息')  # 需要查看个人信息权限
def get_user_info(request):
    """获取当前用户信息"""
    try:
        user = request.user
        return Response({
            "code": 200,
            "message": "获取成功",
            "data": UserSerializer(user).data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
@require_permission('更新个人信息')  # 需要更新个人信息权限
def update_user_info(request):
    """更新用户信息"""
    try:
        user = request.user
        serializer = UserUpdateSerializer(user, data=request.data, partial=True)
        
        if serializer.is_valid():
            user_service = UserService(UserMapper())
            updated_user = user_service.update_user(user.id, serializer.validated_data)
            
            return Response({
                "code": 200,
                "message": "更新成功",
                "data": UserSerializer(updated_user).data
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                "code": 400,
                "message": "数据验证失败",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
            
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@require_permission('修改密码')  # 需要修改密码权限
def change_password(request):
    """修改密码"""
    try:
        user = request.user
        serializer = UserPasswordChangeSerializer(data=request.data)
        
        if serializer.is_valid():
            user_service = UserService(UserMapper())
            user_service.change_password(
                user.id,
                serializer.validated_data['old_password'],
                serializer.validated_data['new_password']
            )
            
            return Response({
                "code": 200,
                "message": "密码修改成功"
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                "code": 400,
                "message": "数据验证失败",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
            
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_permission('查看所有用户')  # 需要查看所有用户权限
def get_all_users(request):
    """获取所有用户列表（管理员功能）"""
    try:
        status_filter = request.query_params.get('status')
        user_service = UserService(UserMapper())
        users = user_service.get_all_users(status=status_filter)
        
        return Response({
            "code": 200,
            "message": "获取成功",
            "data": UserSerializer(users, many=True).data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_permission('查看指定用户')  # 需要查看指定用户权限
def get_user_by_id(request, user_id):
    """根据ID获取用户信息"""
    try:
        user_service = UserService(UserMapper())
        user = user_service.get_user_by_id(user_id)
        
        if user:
            return Response({
                "code": 200,
                "message": "获取成功",
                "data": UserSerializer(user).data
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                "code": 404,
                "message": "用户不存在"
            }, status=status.HTTP_404_NOT_FOUND)
            
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
@require_permission('更新用户状态')  # 需要更新用户状态权限
def update_user_status(request, user_id):
    """更新用户状态（管理员功能）"""
    try:
        status_value = request.data.get('status')
        if status_value not in [0, 1]:
            return Response({
                "code": 400,
                "message": "状态值无效，只能是0或1"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        user_service = UserService(UserMapper())
        user = user_service.update_user_status(user_id, status_value)
        
        return Response({
            "code": 200,
            "message": "状态更新成功",
            "data": UserSerializer(user).data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
@require_role('admin')  # 只有管理员角色才能删除用户
def delete_user(request, user_id):
    """删除用户（软删除）"""
    try:
        user_service = UserService(UserMapper())
        user = user_service.delete_user(user_id)
        
        return Response({
            "code": 200,
            "message": "用户删除成功",
            "data": UserSerializer(user).data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([AllowAny])
# @require_role('admin')
def test(request):

    # 业务逻辑

    response_data = {
        "code": 200,
        "message": "获取成功",
    }
    
    # 获取用户ID，处理未登录情况
    try:
        user_id = str(request.user.id) if request.user.is_authenticated else 'anonymous'
    except:
        user_id = 'anonymous'
    
    try:
        history_id = ContractAgent.record_api_history(
            request=request,
            api_code='user.test.tests',
            user_id=user_id,
            status_code=200,
            response_data=response_data,
            started_at=timezone.now(),
            finished_at=timezone.now(),
        )

        ContractAgent.link_history_and_increment_usage(
            session_id='',
            api_history_id=history_id,
            user_id=(str(request.user.id) if getattr(request.user, 'is_authenticated', False) else 'anonymous'),
            api_code='user.test.tests',
            now_dt=timezone.now(),
        )
        usage.use_count = (usage.use_count or 0) + 1
        usage.last_used_at = timezone.now()
        usage.save()
        print(f"API历史记录成功，ID: {history_id}")  # 添加成功日志
    except Exception as e:
        print(f"API历史记录失败: {str(e)}")  # 添加错误日志
        import traceback
        traceback.print_exc()  # 打印完整错误堆栈
        pass
    
    return JsonResponse({
        "code": 200,
        "message":"测试测试"
    })