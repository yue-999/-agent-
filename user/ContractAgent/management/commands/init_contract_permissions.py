from django.core.management.base import BaseCommand
from user.index.pojo.permissionModels import Permission, ApiResource


class Command(BaseCommand):
    help = '初始化ContractAgent应用的权限数据'

    def handle(self, *args, **options):
        self.stdout.write('开始初始化ContractAgent权限...')
        
        # 定义ContractAgent的权限
        contract_permissions = [
            {
                'name': '合同分析',
                'description': '允许用户进行基础合同风险分析',
                'type': 'api',
                'api_path': '/contract/analyze/',
                'http_method': 'POST',
                'is_public': False
            },
            {
                'name': '高级合同分析',
                'description': '允许用户进行高级AI合同分析',
                'type': 'api',
                'api_path': '/contract/advanced-analysis/',
                'http_method': 'POST',
                'is_public': False
            },
            {
                'name': '查看分析历史',
                'description': '允许用户查看自己的合同分析历史',
                'type': 'api',
                'api_path': '/contract/history/',
                'http_method': 'GET',
                'is_public': False
            },
            {
                'name': '查看分析统计',
                'description': '允许管理员查看所有用户的分析统计信息',
                'type': 'api',
                'api_path': '/contract/statistics/',
                'http_method': 'GET',
                'is_public': False
            }
        ]
        
        # 创建权限记录
        created_count = 0
        for perm_data in contract_permissions:
            permission, created = Permission.objects.get_or_create(
                name=perm_data['name'],
                defaults={
                    'description': perm_data['description'],
                    'type': perm_data['type'],
                    'api_path': perm_data['api_path'],
                    'http_method': perm_data['http_method'],
                    'is_public': perm_data['is_public'],
                    'status': 1
                }
            )
            
            if created:
                created_count += 1
                self.stdout.write(f'创建权限: {perm_data["name"]}')
            else:
                self.stdout.write(f'权限已存在: {perm_data["name"]}')
        
        # 创建API资源记录
        api_resources = [
            {
                'name': '合同分析API',
                'code': 'contract_analyze',
                'api_path': '/contract/analyze/',
                'http_method': 'POST',
                'description': '合同风险分析接口',
                'category': 'contract_analysis'
            },
            {
                'name': '高级合同分析API',
                'code': 'contract_advanced_analyze',
                'api_path': '/contract/advanced-analysis/',
                'http_method': 'POST',
                'description': '高级AI合同分析接口',
                'category': 'contract_analysis'
            },
            {
                'name': '分析历史API',
                'code': 'contract_history',
                'api_path': '/contract/history/',
                'http_method': 'GET',
                'description': '获取分析历史接口',
                'category': 'contract_analysis'
            },
            {
                'name': '分析统计API',
                'code': 'contract_statistics',
                'api_path': '/contract/statistics/',
                'http_method': 'GET',
                'description': '获取分析统计接口',
                'category': 'contract_analysis'
            }
        ]
        
        resource_created_count = 0
        for resource_data in api_resources:
            resource, created = ApiResource.objects.get_or_create(
                code=resource_data['code'],
                defaults={
                    'name': resource_data['name'],
                    'api_path': resource_data['api_path'],
                    'http_method': resource_data['http_method'],
                    'description': resource_data['description'],
                    'category': resource_data['category'],
                    'status': 1,
                    'is_public': False
                }
            )
            
            if created:
                resource_created_count += 1
                self.stdout.write(f'创建API资源: {resource_data["name"]}')
            else:
                self.stdout.write(f'API资源已存在: {resource_data["name"]}')
        
        self.stdout.write(
            self.style.SUCCESS(
                f'ContractAgent权限初始化完成！'
                f'创建了 {created_count} 个权限，{resource_created_count} 个API资源'
            )
        )
