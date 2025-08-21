from django.urls import path
from index.controller import userController


app_name = 'index'

urlpatterns = [
    # 用户认证相关
    path('user/login/', userController.login, name='user_login'),
    path('user/register/', userController.register, name='user_register'),
    
    # 用户信息管理
    path('user/info/', userController.get_user_info, name='user_info'),
    path('user/update/', userController.update_user_info, name='user_update'),
    path('user/change-password/', userController.change_password, name='change_password'),
    
    # 用户管理（管理员功能）
    path('users/', userController.get_all_users, name='get_all_users'),
    path('users/<int:user_id>/', userController.get_user_by_id, name='get_user_by_id'),
    path('users/<int:user_id>/status/', userController.update_user_status, name='update_user_status'),
    path('users/<int:user_id>/delete/', userController.delete_user, name='delete_user'),
]
