from django.db import connection
import json

class CompanyRepository:
    """公司数据访问层 - 对应 Spring 的 Repository"""
    
    def __init__(self, table_name='companies'):
        self.table_name = table_name
    
    def find_all(self):
        """获取所有公司 - 对应 Spring 的 findAll()"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {self.table_name}")
            columns = [col[0] for col in cursor.description]
            companies_data = cursor.fetchall()
        
        data = []
        for row in companies_data:
            company_dict = dict(zip(columns, row))
            data.append(company_dict)
        return data
    
    def find_by_id(self, company_id):
        """根据ID获取公司 - 对应 Spring 的 findById()"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {self.table_name} WHERE id = %s", [company_id])
            columns = [col[0] for col in cursor.description]
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return dict(zip(columns, row))
    
    def find_by_industry(self, industry):
        """按行业查找公司 - 对应 Spring 的 findByIndustry()"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {self.table_name} WHERE industry LIKE %s", [f"%{industry}%"])
            columns = [col[0] for col in cursor.description]
            companies_data = cursor.fetchall()
        
        return [dict(zip(columns, row)) for row in companies_data]
    
    def find_by_status(self, status):
        """按状态查找公司 - 对应 Spring 的 findByStatus()"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {self.table_name} WHERE status LIKE %s", [f"%{status}%"])
            columns = [col[0] for col in cursor.description]
            companies_data = cursor.fetchall()
        
        return [dict(zip(columns, row)) for row in companies_data]
    
    def find_by_region(self, region):
        """按地区查找公司 - 对应 Spring 的 findByRegion()"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {self.table_name} WHERE region LIKE %s", [f"%{region}%"])
            columns = [col[0] for col in cursor.description]
            companies_data = cursor.fetchall()
        
        return [dict(zip(columns, row)) for row in companies_data]
    
    def search(self, query, filters=None):
        """搜索公司 - 对应 Spring 的 search()"""
        conditions = []
        params = []
        
        if query:
            conditions.append("(name LIKE %s OR used_name LIKE %s OR legal_person LIKE %s OR credit_code LIKE %s)")
            search_term = f"%{query}%"
            params.extend([search_term, search_term, search_term, search_term])
        
        if filters:
            if filters.get('industry'):
                conditions.append("industry LIKE %s")
                params.append(f"%{filters['industry']}%")
            
            if filters.get('status'):
                conditions.append("status LIKE %s")
                params.append(f"%{filters['status']}%")
            
            if filters.get('region'):
                conditions.append("region LIKE %s")
                params.append(f"%{filters['region']}%")
        
        sql = f"SELECT * FROM {self.table_name}"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            columns = [col[0] for col in cursor.description]
            companies_data = cursor.fetchall()
        
        return [dict(zip(columns, row)) for row in companies_data]
    
    def save(self, company_data):
        """保存公司 - 对应 Spring 的 save()"""
        with connection.cursor() as cursor:
            if 'id' in company_data and company_data['id']:
                # 更新
                fields = [f"{k} = %s" for k in company_data.keys() if k != 'id']
                values = [v for k, v in company_data.items() if k != 'id']
                values.append(company_data['id'])
                
                sql = f"UPDATE {self.table_name} SET {', '.join(fields)} WHERE id = %s"
                cursor.execute(sql, values)
            else:
                # 插入
                fields = list(company_data.keys())
                placeholders = ['%s'] * len(fields)
                values = list(company_data.values())
                
                sql = f"INSERT INTO {self.table_name} ({', '.join(fields)}) VALUES ({', '.join(placeholders)})"
                cursor.execute(sql, values)
                company_data['id'] = cursor.lastrowid
        
        return company_data
    
    def delete(self, company_id):
        """删除公司 - 对应 Spring 的 deleteById()"""
        with connection.cursor() as cursor:
            cursor.execute(f"DELETE FROM {self.table_name} WHERE id = %s", [company_id])
            return cursor.rowcount > 0
    
    def count(self):
        """获取公司总数 - 对应 Spring 的 count()"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT COUNT(*) FROM {self.table_name}")
            return cursor.fetchone()[0]
    
    def count_by_status(self, status):
        """按状态统计公司数量"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT COUNT(*) FROM {self.table_name} WHERE status = %s", [status])
            return cursor.fetchone()[0]
    
    def get_average_capital(self):
        """获取平均注册资本"""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT AVG(registered_capital) FROM {self.table_name} WHERE registered_capital IS NOT NULL")
            result = cursor.fetchone()[0]
            return float(result) if result else 0
    
    def get_industry_stats(self, limit=10):
        """获取行业统计"""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT industry, COUNT(*) as count 
                FROM {self.table_name} 
                WHERE industry IS NOT NULL 
                GROUP BY industry 
                ORDER BY count DESC 
                LIMIT %s
            """, [limit])
            return [{'industry': row[0], 'count': row[1]} for row in cursor.fetchall()]
    
    def get_region_stats(self, limit=10):
        """获取地区统计"""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT region, COUNT(*) as count 
                FROM {self.table_name} 
                WHERE region IS NOT NULL 
                GROUP BY region 
                ORDER BY count DESC 
                LIMIT %s
            """, [limit])
            return [{'region': row[0], 'count': row[1]} for row in cursor.fetchall()]
