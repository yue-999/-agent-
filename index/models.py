from django.db import models

# Create your models here.

class Company(models.Model):
    """公司信息模型 - 完全匹配现有的 companies 表结构"""
    
    # 主键字段
    id = models.AutoField(primary_key=True)
    
    # 基本信息字段
    credit_code = models.CharField(max_length=20, blank=True, null=True, verbose_name='统一社会信用代码')
    name = models.CharField(max_length=100, verbose_name='企业名称')
    legal_person = models.CharField(max_length=50, blank=True, null=True, verbose_name='法定代表人')
    company_type = models.CharField(max_length=100, blank=True, null=True, verbose_name='公司类型')
    status = models.CharField(max_length=50, blank=True, null=True, verbose_name='经营状态')
    
    # 时间相关字段
    establish_date = models.DateField(blank=True, null=True, verbose_name='成立日期')
    approval_date = models.DateField(blank=True, null=True, verbose_name='审批日期')
    business_term = models.CharField(max_length=100, blank=True, null=True, verbose_name='营业期限')
    
    # 资本相关字段
    registered_capital = models.DecimalField(max_digits=20, decimal_places=2, blank=True, null=True, verbose_name='注册资本')
    paid_in_capital = models.DecimalField(max_digits=20, decimal_places=2, blank=True, null=True, verbose_name='实缴资本')
    
    # 分类信息字段
    industry = models.CharField(max_length=100, blank=True, null=True, verbose_name='所属行业')
    region = models.CharField(max_length=100, blank=True, null=True, verbose_name='行政区域')
    
    # 注册信息字段
    registration_no = models.CharField(max_length=50, blank=True, null=True, verbose_name='工商注册号')
    organization_code = models.CharField(max_length=20, blank=True, null=True, verbose_name='组织机构代码')
    taxpayer_id = models.CharField(max_length=50, blank=True, null=True, verbose_name='纳税人识别号')
    taxpayer_qualification = models.CharField(max_length=50, blank=True, null=True, verbose_name='纳税人资格')
    
    # 人员信息字段
    social_security = models.IntegerField(blank=True, null=True, verbose_name='社保人数')
    
    # 其他信息字段
    registration_authority = models.CharField(max_length=100, blank=True, null=True, verbose_name='登记机关')
    used_name = models.CharField(max_length=200, blank=True, null=True, verbose_name='曾用名')
    address = models.CharField(max_length=200, blank=True, null=True, verbose_name='地址')
    business_scope = models.TextField(blank=True, null=True, verbose_name='经营范围')
    park_name = models.CharField(max_length=100, blank=True, null=True, verbose_name='园区名称')
    website = models.CharField(max_length=100, blank=True, null=True, verbose_name='网址')
    email = models.CharField(max_length=100, blank=True, null=True, verbose_name='邮箱')
    phone = models.CharField(max_length=50, blank=True, null=True, verbose_name='电话')
    company_size = models.CharField(max_length=50, blank=True, null=True, verbose_name='企业规模')
    annual_report = models.CharField(max_length=100, blank=True, null=True, verbose_name='年报')

    class Meta:
        verbose_name = '公司'
        verbose_name_plural = '公司'
        db_table = 'companies'  # 使用现有的表名
        managed = False  # 告诉 Django 不要管理这个表（不创建、修改、删除表结构）

    def __str__(self):
        return self.name or f'公司 {self.id}'

    def get_absolute_url(self):
        return f'/company/{self.id}/'
    
    @property
    def is_active(self):
        """判断公司是否活跃（基于经营状态）"""
        if self.status:
            return self.status not in ['注销', '吊销', '停业', '清算']
        return True
    
    @property
    def display_name(self):
        """显示名称（优先使用企业名称，如果没有则使用曾用名）"""
        if self.name:
            return self.name
        elif self.used_name:
            return self.used_name
        return f'公司 {self.id}'
    
    @property
    def display_industry(self):
        """显示行业信息"""
        if self.industry:
            return self.industry
        return '未指定'
    
    @property
    def display_address(self):
        """显示地址信息"""
        if self.address:
            return self.address
        elif self.region:
            return self.region
        return '地址未提供'
    
    @property
    def display_capital(self):
        """显示注册资本信息"""
        if self.registered_capital:
            return f"{self.registered_capital}万元"
        return '注册资本未提供'

# 如果您需要其他模型，可以在这里继续添加
class Department(models.Model):
    """部门模型"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='departments', verbose_name='所属公司')
    name = models.CharField(max_length=100, verbose_name='部门名称')
    description = models.TextField(blank=True, null=True, verbose_name='部门描述')
    manager = models.CharField(max_length=100, blank=True, null=True, verbose_name='部门经理')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '部门'
        verbose_name_plural = '部门'
        db_table = 'departments'  # 如果这个表也存在的话
        managed = False  # 不管理表结构
        ordering = ['name']

    def __str__(self):
        return f"{self.company.display_name} - {self.name}"