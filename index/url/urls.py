from django.urls import path
from index.controller import views

app_name = 'index'

urlpatterns = [
    # 主页
    path('', views.index, name='index'),
    
    # 基础 CRUD 操作
    path('companies/', views.company_list, name='company_list'),
    path('companies/<int:company_id>/', views.company_detail, name='company_detail'),
    path('companies/create/', views.create_company, name='create_company'),
    path('companies/<int:company_id>/update/', views.update_company, name='update_company'),
    path('companies/<int:company_id>/delete/', views.delete_company, name='delete_company'),
    
    # 搜索和筛选
    path('companies/search/', views.search_companies, name='search_companies'),
    path('companies/industry/<str:industry>/', views.companies_by_industry, name='companies_by_industry'),
    path('companies/status/<str:status>/', views.companies_by_status, name='companies_by_status'),
    path('companies/region/<str:region>/', views.companies_by_region, name='companies_by_region'),
    
    # 统计信息
    path('companies/stats/', views.company_stats, name='company_stats'),
    path('companies/summary/', views.company_summary, name='company_summary'),
]
