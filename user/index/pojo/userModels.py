# models.py
from django.db import models
from django.contrib.auth.hashers import make_password, check_password


class CustomUser(models.Model):
    """
    用户模型，完全匹配现有数据库表结构
    """
    # 主键ID (对应数据库的bigint字段)
    id = models.BigAutoField(primary_key=True, verbose_name='ID')
    
    # 用户名 (varchar(50), 非空, 唯一)
    username = models.CharField(max_length=50, unique=True, verbose_name='用户名')
    
    # 密码 (varchar(255), 非空)
    password = models.CharField(max_length=255, verbose_name='密码')
    
    # 邮箱 (varchar(100), 可空)
    email = models.EmailField(max_length=100, blank=True, null=True, verbose_name='邮箱')
    
    # 状态字段：1-启用, 0-禁用 (tinyint, 可空)
    status = models.SmallIntegerField(
        choices=((1, '启用'), (0, '禁用')),
        default=1,
        blank=True,
        null=True,
        verbose_name='状态'
    )
    
    # 统一社会信用代码 (varchar(255), 可空)
    usci = models.CharField(max_length=255, blank=True, null=True, verbose_name='统一社会信用代码')
    
    # 营业执照 (varchar(255), 可空)
    business_license = models.CharField(max_length=255, blank=True, null=True, verbose_name='营业执照')
    
    # 创建时间 (timestamp, 可空)
    created_at = models.DateTimeField(auto_now_add=True, blank=True, null=True, verbose_name='创建时间')
    
    # 更新时间 (timestamp, 可空)
    updated_at = models.DateTimeField(auto_now=True, blank=True, null=True, verbose_name='更新时间')

    class Meta:
        db_table = 'users'  # 指定表名
        verbose_name = '用户'
        verbose_name_plural = '用户'
        ordering = ['-created_at']

    def __str__(self):
        return self.username

    @property
    def is_active_user(self):
        """判断用户是否启用"""
        return self.status == 1

    def set_password(self, raw_password):
        """设置加密密码"""
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        """验证密码"""
        return check_password(raw_password, self.password)

    # 为了兼容Django认证系统，添加必要的属性
    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    def get_username(self):
        return self.username

    # Django认证系统要求的属性
    USERNAME_FIELD = 'username'  # 用户名字段
    REQUIRED_FIELDS = []  # 创建超级用户时需要的字段（USERNAME_FIELD不能包含在内）
    
    @property
    def is_staff(self):
        """是否为员工"""
        return self.status == 1
    
    @property
    def is_superuser(self):
        """是否为超级用户"""
        return self.status == 1
    
    @property
    def is_active(self):
        """用户是否激活 - JWT认证需要"""
        return self.status == 1