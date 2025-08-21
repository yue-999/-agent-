import json
import time
from django.http import JsonResponse
from django.conf import settings
from rest_framework import status
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from index.pojo.userModels import CustomUser


class PermissionMiddleware:
    """权限中间件 - 只做基础验证和日志记录"""
    
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # 跳过不需要验证的路径
        if self._should_skip_permission_check(request.path):
            return self.get_response(request)
        
        # 验证JWT token
        user = self._authenticate_user(request)
        if not user:
            return JsonResponse({
                'code': 401,
                'message': '未提供访问令牌或令牌无效'
            }, status=status.HTTP_401_UNAUTHORIZED)
        
        # 记录API访问日志
        self._log_api_access(user, request)
        
        return self.get_response(request)
    
    def _should_skip_permission_check(self, path):
        """判断是否需要跳过权限检查"""
        skip_paths = [
            '/user/login/',
            '/user/register/',
            '/admin/',
            '/static/',
            '/media/',
            '/favicon.ico'
        ]
        return any(path.startswith(skip_path) for skip_path in skip_paths)
    
    def _authenticate_user(self, request):
        """验证用户身份"""
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return None
        
        try:
            token = auth_header.split(' ')[1]
            access_token = AccessToken(token)
            user_id = access_token['user_id']
            
            # 获取用户信息
            user = CustomUser.objects.get(id=user_id, status=1)
            request.user = user
            return user
            
        except (InvalidToken, TokenError, CustomUser.DoesNotExist):
            return None
    
    def _log_api_access(self, user, request):
        """记录API访问日志"""
        try:
            log_data = {
                'user_id': user.id,
                'username': user.username,
                'api_path': request.path,
                'method': request.method,
                'ip_address': self._get_client_ip(request),
                'user_agent': request.META.get('HTTP_USER_AGENT', ''),
                'timestamp': time.time()
            }
            
            # 这里可以将日志写入数据库或文件
            # 暂时打印到控制台，生产环境建议写入日志文件
            print(f"API访问日志: {json.dumps(log_data, ensure_ascii=False)}")
            
        except Exception as e:
            print(f"记录API访问日志失败: {e}")
    
    def _get_client_ip(self, request):
        """获取客户端IP地址"""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip


class RateLimitMiddleware:
    """API访问频率限制中间件"""
    
    def __init__(self, get_response):
        self.get_response = get_response
        self.rate_limit_cache = {}  # 简单的内存缓存，生产环境建议使用Redis

    def __call__(self, request):
        # 检查访问频率
        if not self._check_rate_limit(request):
            return JsonResponse({
                'code': 429,
                'message': '访问频率过高，请稍后再试'
            }, status=status.HTTP_429_TOO_MANY_REQUESTS)
        
        return self.get_response(request)
    
    def _check_rate_limit(self, request):
        """检查访问频率限制"""
        # 这里可以实现具体的频率限制逻辑
        # 可以根据用户ID、IP地址、API路径等进行限制
        return True  # 暂时返回True，不进行限制
