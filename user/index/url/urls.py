from django.urls import path
from django.views.generic import TemplateView
from user.index.controller import userController
from user.index.controller import permissionController


app_name = 'index'

urlpatterns = [
    path('test/mytest/', userController.test, name='test'),

    # 用户相关
    path('user/login/', userController.login, name='login'),
    path('user/register/', userController.register, name='register'),
    path('user/info/', userController.get_user_info, name='get_user_info'),
    path('user/update/', userController.update_user_info, name='update_user_info'),
    path('user/change-password/', userController.change_password, name='change_password'),
    path('users/', userController.get_all_users, name='get_all_users'),
    path('users/<int:user_id>/', userController.get_user_by_id, name='get_user_by_id'),
    path('users/<int:user_id>/status/', userController.update_user_status, name='update_user_status'),
    path('users/<int:user_id>/delete/', userController.delete_user, name='delete_user'),
    
    # 权限管理相关
    path('permissions/current-user/', permissionController.get_current_user_permissions, name='get_current_user_permissions'),
    path('permissions/roles/', permissionController.get_all_roles, name='get_all_roles'),
    path('permissions/permissions/', permissionController.get_all_permissions, name='get_all_permissions'),
    path('permissions/resources/', permissionController.get_all_api_resources, name='get_all_api_resources'),
    path('permissions/users/<int:user_id>/roles/', permissionController.get_user_role_info, name='get_user_role_info'),
    path('permissions/assign-role/', permissionController.assign_role_to_user, name='assign_role_to_user'),
    
    # 权限演示页面
    path('demo/', TemplateView.as_view(template_name='permission_demo.html'), name='permission_demo'),


]
