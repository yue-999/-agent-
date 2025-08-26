from django.db import models
from django.utils import timezone


class Role(models.Model):
    """角色模型"""
    id = models.BigAutoField(primary_key=True, verbose_name='ID')
    name = models.CharField(max_length=50, unique=True, verbose_name='角色名称')
    description = models.CharField(max_length=255, blank=True, null=True, verbose_name='角色描述')
    status = models.SmallIntegerField(
        choices=((1, '启用'), (0, '禁用')),
        default=1,
        blank=True,
        null=True,
        verbose_name='状态'
    )
    created_at = models.DateTimeField(auto_now_add=True, blank=True, null=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, blank=True, null=True, verbose_name='更新时间')

    class Meta:
        db_table = 'roles'
        managed = False
        verbose_name = '角色'
        verbose_name_plural = '角色'

    def __str__(self):
        return self.name


class Permission(models.Model):
    """权限模型 - 适配现有表结构"""
    id = models.BigAutoField(primary_key=True, verbose_name='ID')
    name = models.CharField(max_length=100, verbose_name='权限名称')
    description = models.CharField(max_length=255, blank=True, null=True, verbose_name='权限描述')
    type = models.SmallIntegerField(blank=True, null=True, verbose_name='权限类型')
    status = models.SmallIntegerField(
        choices=((1, '启用'), (0, '禁用')),
        default=1,
        blank=True,
        null=True,
        verbose_name='状态'
    )
    created_at = models.DateTimeField(auto_now_add=True, blank=True, null=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, blank=True, null=True, verbose_name='更新时间')
    api_path = models.CharField(max_length=255, blank=True, null=True, verbose_name='API路径')
    http_method = models.SmallIntegerField(blank=True, null=True, verbose_name='HTTP方法')
    is_public = models.SmallIntegerField(
        choices=((1, '是'), (0, '否')),
        default=0,
        blank=True,
        null=True,
        verbose_name='是否公开'
    )

    class Meta:
        db_table = 'permissions'
        managed = False
        verbose_name = '权限'
        verbose_name_plural = '权限'

    def __str__(self):
        return self.name


class ApiResource(models.Model):
    """API资源模型"""
    id = models.BigAutoField(primary_key=True, verbose_name='ID')
    name = models.CharField(max_length=100, verbose_name='资源名称')
    code = models.CharField(max_length=50, unique=True, verbose_name='资源编码')
    api_path = models.CharField(max_length=500, verbose_name='API路径')
    http_method = models.CharField(max_length=10, verbose_name='HTTP方法')
    description = models.TextField(blank=True, null=True, verbose_name='资源描述')
    category = models.CharField(max_length=50, blank=True, null=True, verbose_name='资源分类')
    status = models.SmallIntegerField(
        choices=((1, '启用'), (0, '禁用')),
        default=1,
        blank=True,
        null=True,
        verbose_name='状态'
    )
    is_public = models.SmallIntegerField(
        choices=((1, '是'), (0, '否')),
        default=0,
        blank=True,
        null=True,
        verbose_name='是否公开'
    )
    created_at = models.DateTimeField(auto_now_add=True, blank=True, null=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, blank=True, null=True, verbose_name='更新时间')

    class Meta:
        db_table = 'api_resources'
        managed = False
        verbose_name = 'API资源'
        verbose_name_plural = 'API资源'
        unique_together = ('api_path', 'http_method')

    def __str__(self):
        return f"{self.name} ({self.http_method} {self.api_path})"


class RolePermission(models.Model):
    """角色权限关联模型"""
    id = models.BigAutoField(primary_key=True, verbose_name='ID')
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='role_permissions', verbose_name='角色')
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name='role_permissions', verbose_name='权限')
    created_at = models.DateTimeField(default=timezone.now, verbose_name='创建时间')

    class Meta:
        db_table = 'role_permissions'
        managed = False
        verbose_name = '角色权限关联'
        verbose_name_plural = '角色权限关联'
        unique_together = ('role', 'permission')

    def __str__(self):
        return f"{self.role.name} - {self.permission.name}"


class PermissionResource(models.Model):
    """权限资源关联模型 - 关联到api_resources表"""
    id = models.BigAutoField(primary_key=True, verbose_name='ID')
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name='permission_resources', verbose_name='权限')
    resource_api = models.ForeignKey(ApiResource, on_delete=models.CASCADE, related_name='permission_resources', verbose_name='API资源')
    permission_level = models.SmallIntegerField(default=1, verbose_name='权限级别')
    created_at = models.DateTimeField(default=timezone.now, verbose_name='创建时间')

    class Meta:
        db_table = 'permission_resources'
        managed = False
        verbose_name = '权限资源关联'
        verbose_name_plural = '权限资源关联'
        unique_together = ('permission', 'resource_api')

    def __str__(self):
        return f"{self.permission.name} - {self.resource_api.name}"


class UserRole(models.Model):
    """用户角色关联模型"""
    id = models.BigAutoField(primary_key=True, verbose_name='ID')
    user_id = models.BigIntegerField(verbose_name='用户ID')
    role_id = models.BigIntegerField(verbose_name='角色ID')
    created_at = models.DateTimeField(default=timezone.now, verbose_name='创建时间')

    class Meta:
        db_table = 'user_roles'
        managed = False
        verbose_name = '用户角色关联'
        verbose_name_plural = '用户角色关联'
        unique_together = ('user_id', 'role_id')

    def __str__(self):
        return f"用户{self.user_id} - 角色{self.role_id}"
