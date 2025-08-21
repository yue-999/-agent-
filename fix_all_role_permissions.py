#!/usr/bin/env python
"""
为所有角色分配正确的权限
"""
import os
import sys
import django

# 设置Django环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'DjangoProject.settings')
sys.path.append('D:/DjangoProject')
django.setup()

from user.index.pojo.permissionModels import Role, Permission, RolePermission

def fix_all_role_permissions():
    print("=== 为所有角色分配权限 ===")
    
    # 定义每个角色应该有的权限
    role_permissions = {
        'super_admin': [
            '用户登录', '用户注册', '查看个人信息', '更新个人信息', '修改密码',
            '查看所有用户', '查看指定用户', '更新用户状态', '删除用户',
            '系统配置管理', '权限管理', '角色管理'
        ],
        'admin': [
            '用户登录', '用户注册', '查看个人信息', '更新个人信息', '修改密码',
            '查看所有用户', '查看指定用户', '更新用户状态', '删除用户',
            '系统配置管理'
        ],
        'user_manager': [
            '用户登录', '用户注册', '查看个人信息', '更新个人信息', '修改密码',
            '查看所有用户', '查看指定用户', '更新用户状态'
        ],
        'normal_user': [
            '用户登录', '用户注册', '查看个人信息', '更新个人信息', '修改密码'
        ],
        'guest': [
            '用户登录', '用户注册'
        ]
    }
    
    # 获取所有权限
    all_permissions = {perm.name: perm for perm in Permission.objects.all()}
    print(f"找到权限: {list(all_permissions.keys())}")
    
    # 为每个角色分配权限
    for role_name, permission_names in role_permissions.items():
        try:
            role = Role.objects.get(name=role_name)
            print(f"\n处理角色: {role.name} (ID: {role.id})")
            
            created_count = 0
            for perm_name in permission_names:
                if perm_name in all_permissions:
                    permission = all_permissions[perm_name]
                    role_perm, created = RolePermission.objects.get_or_create(
                        role=role,
                        permission=permission
                    )
                    if created:
                        created_count += 1
                        print(f"  ✓ 分配权限: {perm_name}")
                    else:
                        print(f"  - 已有权限: {perm_name}")
                else:
                    print(f"  ✗ 权限不存在: {perm_name}")
            
            # 验证结果
            total_perms = RolePermission.objects.filter(role=role).count()
            print(f"  角色 {role.name} 现在总共有 {total_perms} 个权限")
            
        except Role.DoesNotExist:
            print(f"错误：找不到角色 {role_name}")
    
    print("\n=== 权限分配完成 ===")

if __name__ == "__main__":
    fix_all_role_permissions()
