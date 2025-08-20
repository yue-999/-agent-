from index.mapper.repositories import CompanyRepository


class CompanyService:
    """公司业务逻辑层 - 对应 Spring 的 Service"""
    
    def __init__(self, company_repository=None):
        # 依赖注入 - 对应 Spring 的 @Autowired
        self.company_repository = company_repository or CompanyRepository()
    
    def get_all_companies(self):
        """获取所有公司 - 业务逻辑"""
        try:
            companies = self.company_repository.find_all()
            # 业务规则：过滤掉已注销的公司
            active_companies = [c for c in companies if c.get('status') != '注销']
            return active_companies
        except Exception as e:
            # 业务规则：记录错误并返回空列表
            print(f"获取公司列表失败: {e}")

            return []
    
    def get_company_by_id(self, company_id):
        """根据ID获取公司详情 - 业务逻辑"""
        try:
            company = self.company_repository.find_by_id(company_id)
            if not company:
                return None
            
            # 业务规则：如果公司已注销，标记为不可用
            if company.get('status') == '注销':
                company['is_available'] = False
            else:
                company['is_available'] = True
            
            return company
        except Exception as e:
            print(f"获取公司详情失败: {e}")
            return None
    
    def get_companies_by_industry(self, industry):
        """按行业获取公司 - 业务逻辑"""
        try:
            companies = self.company_repository.find_by_industry(industry)
            # 业务规则：只返回在业的公司
            active_companies = [c for c in companies if c.get('status') == '在业']
            return active_companies
        except Exception as e:
            print(f"按行业获取公司失败: {e}")
            return []
    
    def get_companies_by_status(self, status):
        """按状态获取公司 - 业务逻辑"""
        try:
            companies = self.company_repository.find_by_status(status)
            return companies
        except Exception as e:
            print(f"按状态获取公司失败: {e}")
            return []
    
    def get_companies_by_region(self, region):
        """按地区获取公司 - 业务逻辑"""
        try:
            companies = self.company_repository.find_by_region(region)
            # 业务规则：按注册资本排序
            sorted_companies = sorted(
                companies, 
                key=lambda x: float(x.get('registered_capital', 0) or 0), 
                reverse=True
            )
            return sorted_companies
        except Exception as e:
            print(f"按地区获取公司失败: {e}")
            return []
    
    def search_companies(self, query, filters=None):
        """搜索公司 - 业务逻辑"""
        try:
            # 业务规则：查询词太短不搜索
            if query and len(query.strip()) < 2:
                return []
            
            companies = self.company_repository.search(query, filters)
            
            # 业务规则：按注册资本排序
            sorted_companies = sorted(
                companies, 
                key=lambda x: float(x.get('registered_capital', 0) or 0), 
                reverse=True
            )
            
            return sorted_companies
        except Exception as e:
            print(f"搜索公司失败: {e}")
            return []
    
    def create_company(self, company_data):
        """创建公司 - 业务逻辑"""
        try:
            # 业务规则：验证必填字段
            required_fields = ['name', 'legal_person', 'status']
            for field in required_fields:
                if not company_data.get(field):
                    raise ValueError(f"字段 {field} 是必填的")
            
            # 业务规则：设置默认值
            if not company_data.get('status'):
                company_data['status'] = '在业'
            
            # 业务规则：验证注册资本格式
            if company_data.get('registered_capital'):
                try:
                    float(company_data['registered_capital'])
                except ValueError:
                    raise ValueError("注册资本必须是数字")
            
            # 保存到数据库
            saved_company = self.company_repository.save(company_data)
            return saved_company
            
        except Exception as e:
            print(f"创建公司失败: {e}")
            raise e
    
    def update_company(self, company_id, company_data):
        """更新公司 - 业务逻辑"""
        try:
            # 业务规则：检查公司是否存在
            existing_company = self.company_repository.find_by_id(company_id)
            if not existing_company:
                raise ValueError("公司不存在")
            
            # 业务规则：不允许修改已注销的公司
            if existing_company.get('status') == '注销':
                raise ValueError("已注销的公司不能修改")
            
            # 添加ID到更新数据中
            company_data['id'] = company_id
            
            # 更新到数据库
            updated_company = self.company_repository.save(company_data)
            return updated_company
            
        except Exception as e:
            print(f"更新公司失败: {e}")
            raise e
    
    def delete_company(self, company_id):
        """删除公司 - 业务逻辑"""
        try:
            # 业务规则：检查公司是否存在
            existing_company = self.company_repository.find_by_id(company_id)
            if not existing_company:
                raise ValueError("公司不存在")
            
            # 业务规则：不允许删除在业的公司
            if existing_company.get('status') == '在业':
                raise ValueError("在业的公司不能删除，请先注销")
            
            # 执行删除
            success = self.company_repository.delete(company_id)
            return success
            
        except Exception as e:
            print(f"删除公司失败: {e}")
            raise e
    
    def get_company_stats(self):
        """获取公司统计信息 - 业务逻辑"""
        try:
            total_companies = self.company_repository.count()
            active_companies = self.company_repository.count_by_status('在业')
            avg_capital = self.company_repository.get_average_capital()
            industry_stats = self.company_repository.get_industry_stats()
            region_stats = self.company_repository.get_region_stats()
            
            return {
                'total_companies': total_companies,
                'active_companies': active_companies,
                'avg_capital': avg_capital,
                'industry_stats': industry_stats,
                'region_stats': region_stats
            }
        except Exception as e:
            print(f"获取统计信息失败: {e}")
            return {
                'total_companies': 0,
                'active_companies': 0,
                'avg_capital': 0,
                'industry_stats': [],
                'region_stats': []
            }
    
    def get_companies_summary(self):
        """获取公司摘要信息 - 业务逻辑"""
        try:
            companies = self.company_repository.find_all()
            
            # 业务规则：计算各种统计
            summary = {
                'total': len(companies),
                'active': len([c for c in companies if c.get('status') == '在业']),
                'inactive': len([c for c in companies if c.get('status') != '在业']),
                'top_industries': self._get_top_industries(companies),
                'top_regions': self._get_top_regions(companies)
            }
            
            return summary
        except Exception as e:
            print(f"获取公司摘要失败: {e}")
            return {}
    
    def _get_top_industries(self, companies, limit=5):
        """获取热门行业 - 私有方法"""
        industry_count = {}
        for company in companies:
            industry = company.get('industry')
            if industry:
                industry_count[industry] = industry_count.get(industry, 0) + 1
        
        # 按数量排序
        sorted_industries = sorted(industry_count.items(), key=lambda x: x[1], reverse=True)
        return [{'industry': item[0], 'count': item[1]} for item in sorted_industries[:limit]]
    
    def _get_top_regions(self, companies, limit=5):
        """获取热门地区 - 私有方法"""
        region_count = {}
        for company in companies:
            region = company.get('region')
            if region:
                region_count[region] = region_count.get(region, 0) + 1
        
        # 按数量排序
        sorted_regions = sorted(region_count.items(), key=lambda x: x[1], reverse=True)
        return [{'region': item[0], 'count': item[1]} for item in sorted_regions[:limit]]
