#!/usr/bin/env python
"""
为现有用户分配角色
"""
import os
import sys
import django

# 设置Django环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'DjangoProject.settings')
sys.path.append('D:/DjangoProject')
django.setup()

from user.index.pojo.permissionModels import Role, UserRole
from user.index.pojo.userModels import CustomUser

def assign_roles_to_users():
    print("=== 为用户分配角色 ===")
    
    # 获取所有角色
    roles = {role.name: role for role in Role.objects.all()}
    print(f"可用角色: {list(roles.keys())}")
    
    # 获取所有用户
    users = CustomUser.objects.all()
    print(f"现有用户数量: {users.count()}")
    
    for user in users:
        print(f"\n处理用户: {user.username} (ID: {user.id})")
        
        # 根据用户名分配角色
        role_name = None
        if user.username in ['superadmin', 'admin']:
            role_name = 'super_admin'
        elif user.username == 'usermanager':
            role_name = 'user_manager'
        elif user.username == 'normaluser':
            role_name = 'normal_user'
        elif user.username == 'guest':
            role_name = 'guest'
        else:
            # 默认分配普通用户角色
            role_name = 'normal_user'
        
        if role_name and role_name in roles:
            role = roles[role_name]
            user_role, created = UserRole.objects.get_or_create(
                user_id=user.id,
                role_id=role.id
            )
            if created:
                print(f"  ✓ 为用户 {user.username} 分配角色: {role.name}")
            else:
                print(f"  - 用户 {user.username} 已有角色: {role.name}")
        else:
            print(f"  ✗ 未找到合适的角色给用户: {user.username}")
    
    print("\n=== 角色分配完成 ===")

if __name__ == "__main__":
    assign_roles_to_users()
