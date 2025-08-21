from django.core.exceptions import ValidationError
from django.db import transaction
from ..pojo.userModels import CustomUser


class UserService:
    """用户服务层"""

    def __init__(self, mapper):
        self.mapper = mapper

    def login(self, username, password):
        """用户登录"""
        if not username or not password:
            raise ValidationError("用户名和密码不能为空")
        
        # 验证用户状态
        user = CustomUser.objects.filter(username=username).first()
        if not user:
            raise ValidationError("用户不存在")
        
        if user.status == 0:
            raise ValidationError("用户已被禁用")
        
        # 验证密码
        if not user.check_password(password):
            raise ValidationError("密码错误")
        
        return user

    def create_user(self, user_data):
        """创建用户"""
        with transaction.atomic():
            # 检查用户名是否已存在
            if CustomUser.objects.filter(username=user_data['username']).exists():
                raise ValidationError("用户名已存在")
            
            # 检查邮箱是否已存在（如果提供了邮箱）
            if user_data.get('email') and CustomUser.objects.filter(email=user_data['email']).exists():
                raise ValidationError("邮箱已存在")
            
            # 创建用户
            user = CustomUser(
                username=user_data['username'],
                email=user_data.get('email'),
                status=user_data.get('status', 1),
                usci=user_data.get('usci'),
                business_license=user_data.get('business_license')
            )
            # 设置加密密码
            user.set_password(user_data['password'])
            user.save()
            
            return user

    def update_user(self, user_id, update_data):
        """更新用户信息"""
        with transaction.atomic():
            user = CustomUser.objects.filter(id=user_id).first()
            if not user:
                raise ValidationError("用户不存在")
            
            # 检查邮箱是否被其他用户使用
            if update_data.get('email') and update_data['email'] != user.email:
                if CustomUser.objects.filter(email=update_data['email']).exclude(id=user_id).exists():
                    raise ValidationError("邮箱已被其他用户使用")
            
            # 更新字段
            for field, value in update_data.items():
                if hasattr(user, field):
                    setattr(user, field, value)
            
            user.save()
            return user

    def delete_user(self, user_id):
        """删除用户（软删除，设置状态为禁用）"""
        user = CustomUser.objects.filter(id=user_id).first()
        if not user:
            raise ValidationError("用户不存在")
        
        user.status = 0
        user.save()
        return user

    def get_user_by_id(self, user_id):
        """根据ID获取用户"""
        return CustomUser.objects.filter(id=user_id).first()

    def get_user_by_username(self, username):
        """根据用户名获取用户"""
        return CustomUser.objects.filter(username=username).first()

    def get_all_users(self, status=None):
        """获取所有用户"""
        queryset = CustomUser.objects.all()
        if status is not None:
            queryset = queryset.filter(status=status)
        return queryset.order_by('-created_at')

    def change_password(self, user_id, old_password, new_password):
        """修改密码"""
        user = CustomUser.objects.filter(id=user_id).first()
        if not user:
            raise ValidationError("用户不存在")
        
        if not user.check_password(old_password):
            raise ValidationError("原密码错误")
        
        user.set_password(new_password)
        user.save()
        return user

    def update_user_status(self, user_id, status):
        """更新用户状态"""
        user = CustomUser.objects.filter(id=user_id).first()
        if not user:
            raise ValidationError("用户不存在")
        
        if status not in [0, 1]:
            raise ValidationError("状态值无效")
        
        user.status = status
        user.save()
        return user