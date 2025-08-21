from django.core.management.base import BaseCommand
from django.contrib.auth.hashers import make_password
from user.index.pojo.userModels import CustomUser
from user.index.pojo.permissionModels import Role, UserRole

class Command(BaseCommand):
    help = '创建测试用户用于权限演示'

    def handle(self, *args, **options):
        self.stdout.write('开始创建测试用户...')
        
        # 创建测试用户
        test_users = [
            {
                'username': 'superadmin',
                'password': 'super123',
                'email': 'superadmin@example.com',
                'role_name': 'super_admin',
                'description': '超级管理员用户'
            },
            {
                'username': 'admin',
                'password': 'admin123',
                'email': 'admin@example.com',
                'role_name': 'admin',
                'description': '系统管理员用户'
            },
            {
                'username': 'usermanager',
                'password': 'manager123',
                'email': 'manager@example.com',
                'role_name': 'user_manager',
                'description': '用户管理员'
            },
            {
                'username': 'normaluser',
                'password': 'user123',
                'email': 'user@example.com',
                'role_name': 'normal_user',
                'description': '普通用户'
            },
            {
                'username': 'guest',
                'password': 'guest123',
                'email': 'guest@example.com',
                'role_name': 'guest',
                'description': '访客用户'
            }
        ]
        
        for user_data in test_users:
            # 创建或获取用户
            user, created = CustomUser.objects.get_or_create(
                username=user_data['username'],
                defaults={
                    'password': make_password(user_data['password']),
                    'email': user_data['email'],
                    'status': 1
                }
            )
            
            if created:
                self.stdout.write(f'创建用户: {user.username}')
            else:
                self.stdout.write(f'用户已存在: {user.username}')
            
            # 分配角色
            try:
                role = Role.objects.get(name=user_data['role_name'])
                user_role, role_created = UserRole.objects.get_or_create(
                    user_id=user.id,
                    role_id=role.id
                )
                if role_created:
                    self.stdout.write(f'为用户 {user.username} 分配角色: {role.name}')
                else:
                    self.stdout.write(f'用户 {user.username} 的角色已存在: {role.name}')
            except Role.DoesNotExist:
                self.stdout.write(self.style.WARNING(f'角色 {user_data["role_name"]} 不存在，跳过用户 {user.username}'))
        
        self.stdout.write(self.style.SUCCESS('测试用户创建完成！'))
        self.stdout.write('\n测试账号信息:')
        self.stdout.write('1. 超级管理员: superadmin / super123')
        self.stdout.write('2. 系统管理员: admin / admin123')
        self.stdout.write('3. 用户管理员: usermanager / manager123')
        self.stdout.write('4. 普通用户: normaluser / user123')
        self.stdout.write('5. 访客用户: guest / guest123')
