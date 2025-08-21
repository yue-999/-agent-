from django.core.management.base import BaseCommand
from django.utils import timezone
from index.pojo.permissionModels import Role, Permission, ApiResource, RolePermission, PermissionResource, UserRole


class Command(BaseCommand):
    help = '使用现有表结构初始化权限系统示例数据'

    def handle(self, *args, **options):
        self.stdout.write('开始初始化权限系统数据（使用现有表结构）...')
        
        # 1. 创建角色
        self.create_roles()
        
        # 2. 创建权限
        self.create_permissions()
        
        # 3. 创建API资源
        self.create_api_resources()
        
        # 4. 创建角色权限关联
        self.create_role_permissions()
        
        # 5. 创建权限资源关联
        self.create_permission_resources()
        
        # 6. 创建用户角色关联
        self.create_user_roles()
        
        self.stdout.write(self.style.SUCCESS('权限系统数据初始化完成！'))

    def create_roles(self):
        """创建角色"""
        roles_data = [
            {'name': 'super_admin', 'description': '超级管理员', 'status': 1},
            {'name': 'admin', 'description': '系统管理员', 'status': 1},
            {'name': 'user_manager', 'description': '用户管理员', 'status': 1},
            {'name': 'normal_user', 'description': '普通用户', 'status': 1},
            {'name': 'guest', 'description': '访客用户', 'status': 1},
        ]
        
        for role_data in roles_data:
            role, created = Role.objects.get_or_create(
                name=role_data['name'],
                defaults=role_data
            )
            if created:
                self.stdout.write(f'创建角色: {role.name}')
            else:
                self.stdout.write(f'角色已存在: {role.name}')

    def create_permissions(self):
        """创建权限 - 适配现有表结构"""
        # HTTP方法映射：1=GET, 2=POST, 3=PUT, 4=DELETE
        permissions_data = [
            # 用户认证权限
            {'name': '用户登录', 'description': '允许用户登录系统', 'type': 1, 'status': 1, 'is_public': 1, 'api_path': '/user/login/', 'http_method': 2},
            {'name': '用户注册', 'description': '允许用户注册账号', 'type': 1, 'status': 1, 'is_public': 1, 'api_path': '/user/register/', 'http_method': 2},
            
            # 用户信息权限
            {'name': '查看个人信息', 'description': '查看自己的用户信息', 'type': 2, 'status': 1, 'is_public': 0, 'api_path': '/user/info/', 'http_method': 1},
            {'name': '更新个人信息', 'description': '更新自己的用户信息', 'type': 2, 'status': 1, 'is_public': 0, 'api_path': '/user/update/', 'http_method': 3},
            {'name': '修改密码', 'description': '修改自己的密码', 'type': 2, 'status': 1, 'is_public': 0, 'api_path': '/user/change-password/', 'http_method': 2},
            
            # 用户管理权限
            {'name': '查看所有用户', 'description': '查看系统中所有用户列表', 'type': 3, 'status': 1, 'is_public': 0, 'api_path': '/users/', 'http_method': 1},
            {'name': '查看指定用户', 'description': '查看指定用户的详细信息', 'type': 3, 'status': 1, 'is_public': 0, 'api_path': '/users/{user_id}/', 'http_method': 1},
            {'name': '更新用户状态', 'description': '启用或禁用用户账号', 'type': 3, 'status': 1, 'is_public': 0, 'api_path': '/users/{user_id}/status/', 'http_method': 3},
            {'name': '删除用户', 'description': '删除用户账号（软删除）', 'type': 3, 'status': 1, 'is_public': 0, 'api_path': '/users/{user_id}/delete/', 'http_method': 4},
            
            # 系统管理权限
            {'name': '系统配置管理', 'description': '管理系统配置参数', 'type': 4, 'status': 1, 'is_public': 0, 'api_path': '/system/config/', 'http_method': 1},
            {'name': '权限管理', 'description': '管理系统权限配置', 'type': 4, 'status': 1, 'is_public': 0, 'api_path': '/system/permissions/', 'http_method': 1},
            {'name': '角色管理', 'description': '管理系统角色配置', 'type': 4, 'status': 1, 'is_public': 0, 'api_path': '/system/roles/', 'http_method': 1},
        ]
        
        for perm_data in permissions_data:
            permission, created = Permission.objects.get_or_create(
                name=perm_data['name'],
                defaults=perm_data
            )
            if created:
                self.stdout.write(f'创建权限: {permission.name}')
            else:
                self.stdout.write(f'权限已存在: {permission.name}')

    def create_api_resources(self):
        """创建API资源"""
        resources_data = [
            # 用户认证接口
            {'name': '用户登录接口', 'code': 'user_login_api', 'api_path': '/user/login/', 'http_method': 'POST', 'description': '用户登录认证', 'category': 'auth', 'status': 1, 'is_public': 1},
            {'name': '用户注册接口', 'code': 'user_register_api', 'api_path': '/user/register/', 'http_method': 'POST', 'description': '用户注册账号', 'category': 'auth', 'status': 1, 'is_public': 1},
            
            # 用户信息接口
            {'name': '获取用户信息', 'code': 'user_info_api', 'api_path': '/user/info/', 'http_method': 'GET', 'description': '获取当前登录用户信息', 'category': 'user', 'status': 1, 'is_public': 0},
            {'name': '更新用户信息', 'code': 'user_update_api', 'api_path': '/user/update/', 'http_method': 'PUT', 'description': '更新当前用户信息', 'category': 'user', 'status': 1, 'is_public': 0},
            {'name': '修改密码接口', 'code': 'user_password_api', 'api_path': '/user/change-password/', 'http_method': 'POST', 'description': '修改用户密码', 'category': 'user', 'status': 1, 'is_public': 0},
            
            # 用户管理接口（管理员）
            {'name': '获取所有用户', 'code': 'users_list_api', 'api_path': '/users/', 'http_method': 'GET', 'description': '获取系统中所有用户列表', 'category': 'admin', 'status': 1, 'is_public': 0},
            {'name': '获取指定用户', 'code': 'user_detail_api', 'api_path': '/users/{user_id}/', 'http_method': 'GET', 'description': '根据ID获取指定用户信息', 'category': 'admin', 'status': 1, 'is_public': 0},
            {'name': '更新用户状态', 'code': 'user_status_api', 'api_path': '/users/{user_id}/status/', 'http_method': 'PUT', 'description': '更新用户账号状态', 'category': 'admin', 'status': 1, 'is_public': 0},
            {'name': '删除用户接口', 'code': 'user_delete_api', 'api_path': '/users/{user_id}/delete/', 'http_method': 'DELETE', 'description': '删除用户账号', 'category': 'admin', 'status': 1, 'is_public': 0},
        ]
        
        for resource_data in resources_data:
            resource, created = ApiResource.objects.get_or_create(
                code=resource_data['code'],
                defaults=resource_data
            )
            if created:
                self.stdout.write(f'创建API资源: {resource.name}')
            else:
                self.stdout.write(f'API资源已存在: {resource.name}')

    def create_role_permissions(self):
        """创建角色权限关联"""
        # 超级管理员拥有所有权限
        super_admin_role = Role.objects.get(name='super_admin')
        all_permissions = Permission.objects.all()
        
        for permission in all_permissions:
            role_perm, created = RolePermission.objects.get_or_create(
                role=super_admin_role,
                permission=permission
            )
            if created:
                self.stdout.write(f'为超级管理员分配权限: {permission.name}')
        
        # 系统管理员权限
        admin_role = Role.objects.get(name='admin')
        admin_permissions = Permission.objects.filter(type__in=[1, 2, 3])  # 认证、用户、管理权限
        for permission in admin_permissions:
            role_perm, created = RolePermission.objects.get_or_create(
                role=admin_role,
                permission=permission
            )
            if created:
                self.stdout.write(f'为系统管理员分配权限: {permission.name}')
        
        # 用户管理员权限
        user_manager_role = Role.objects.get(name='user_manager')
        user_permissions = Permission.objects.filter(type__in=[1, 2, 3])  # 认证、用户、管理权限（除了删除用户）
        user_permissions = user_permissions.exclude(name='删除用户')
        for permission in user_permissions:
            role_perm, created = RolePermission.objects.get_or_create(
                role=user_manager_role,
                permission=permission
            )
            if created:
                self.stdout.write(f'为用户管理员分配权限: {permission.name}')
        
        # 普通用户权限
        normal_user_role = Role.objects.get(name='normal_user')
        normal_permissions = Permission.objects.filter(type__in=[1, 2])  # 认证、用户信息权限
        for permission in normal_permissions:
            role_perm, created = RolePermission.objects.get_or_create(
                role=normal_user_role,
                permission=permission
            )
            if created:
                self.stdout.write(f'为普通用户分配权限: {permission.name}')
        
        # 访客用户权限
        guest_role = Role.objects.get(name='guest')
        guest_permissions = Permission.objects.filter(type=1)  # 只有认证权限
        for permission in guest_permissions:
            role_perm, created = RolePermission.objects.get_or_create(
                role=guest_role,
                permission=permission
            )
            if created:
                self.stdout.write(f'为访客用户分配权限: {permission.name}')

    def create_permission_resources(self):
        """创建权限资源关联 - 使用resource_api字段"""
        # 用户登录权限关联
        login_permission = Permission.objects.get(name='用户登录')
        login_resource = ApiResource.objects.get(code='user_login_api')
        perm_res, created = PermissionResource.objects.get_or_create(
            permission=login_permission,
            resource_api=login_resource,
            defaults={'permission_level': 1}
        )
        if created:
            self.stdout.write(f'创建权限资源关联: {login_permission.name} - {login_resource.name}')
        
        # 用户注册权限关联
        register_permission = Permission.objects.get(name='用户注册')
        register_resource = ApiResource.objects.get(code='user_register_api')
        perm_res, created = PermissionResource.objects.get_or_create(
            permission=register_permission,
            resource_api=register_resource,
            defaults={'permission_level': 1}
        )
        if created:
            self.stdout.write(f'创建权限资源关联: {register_permission.name} - {register_resource.name}')
        
        # 用户信息权限关联
        info_read_permission = Permission.objects.get(name='查看个人信息')
        info_resource = ApiResource.objects.get(code='user_info_api')
        perm_res, created = PermissionResource.objects.get_or_create(
            permission=info_read_permission,
            resource_api=info_resource,
            defaults={'permission_level': 1}
        )
        if created:
            self.stdout.write(f'创建权限资源关联: {info_read_permission.name} - {info_resource.name}')
        
        # 继续创建其他权限资源关联...
        # 这里可以继续添加其他权限和资源的关联关系

    def create_user_roles(self):
        """创建用户角色关联"""
        # 假设用户ID为1的是超级管理员
        user_role, created = UserRole.objects.get_or_create(
            user_id=1,
            role_id=1
        )
        if created:
            self.stdout.write('为用户1分配超级管理员角色')
        
        # 假设用户ID为2的是系统管理员
        user_role, created = UserRole.objects.get_or_create(
            user_id=2,
            role_id=2
        )
        if created:
            self.stdout.write('为用户2分配系统管理员角色')
        
        # 假设用户ID为3的是用户管理员
        user_role, created = UserRole.objects.get_or_create(
            user_id=3,
            role_id=3
        )
        if created:
            self.stdout.write('为用户3分配用户管理员角色')
        
        # 假设用户ID为4的是普通用户
        user_role, created = UserRole.objects.get_or_create(
            user_id=4,
            role_id=4
        )
        if created:
            self.stdout.write('为用户4分配普通用户角色')
        
        # 假设用户ID为5的是访客用户
        user_role, created = UserRole.objects.get_or_create(
            user_id=5,
            role_id=5
        )
        if created:
            self.stdout.write('为用户5分配访客用户角色')
