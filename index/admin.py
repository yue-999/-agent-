from django.contrib import admin
from index.models import Company, Department

@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'legal_person', 'company_type', 'status', 'industry', 'region', 'establish_date']
    list_filter = ['status', 'company_type', 'industry', 'region', 'establish_date']
    search_fields = ['name', 'used_name', 'legal_person', 'credit_code', 'registration_no']
    list_editable = ['status']
    readonly_fields = ['id']
    
    fieldsets = (
        ('基本信息', {
            'fields': ('id', 'name', 'used_name', 'legal_person', 'company_type', 'status')
        }),
        ('注册信息', {
            'fields': ('credit_code', 'registration_no', 'organization_code', 'taxpayer_id', 'taxpayer_qualification')
        }),
        ('时间信息', {
            'fields': ('establish_date', 'approval_date', 'business_term')
        }),
        ('资本信息', {
            'fields': ('registered_capital', 'paid_in_capital')
        }),
        ('分类信息', {
            'fields': ('industry', 'region', 'company_size')
        }),
        ('联系信息', {
            'fields': ('address', 'phone', 'email', 'website')
        }),
        ('其他信息', {
            'fields': ('business_scope', 'park_name', 'social_security', 'registration_authority', 'annual_report')
        }),
    )
    
    list_per_page = 50
    date_hierarchy = 'establish_date'

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'company', 'manager', 'created_at']
    list_filter = ['company', 'created_at']
    search_fields = ['name', 'description', 'manager']
    autocomplete_fields = ['company']
