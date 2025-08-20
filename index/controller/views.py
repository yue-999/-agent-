from django.shortcuts import render
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from index.service.services import CompanyService
from index.mapper.repositories import CompanyRepository
import json

# 依赖注入 - 对应 Spring 的 @Autowired
company_repository = CompanyRepository()
company_service = CompanyService(company_repository)

def index(request):
    """主页视图"""
    return render(request, 'index.html')

def company_list(request):
    """获取所有公司列表 - 对应 Spring 的 @GetMapping"""
    try:
        companies = company_service.get_all_companies()
        json_str = json.dumps({'companies': companies}, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def company_detail(request, company_id):
    """获取特定公司详情 - 对应 Spring 的 @GetMapping("/{id}")"""
    try:
        company = company_service.get_company_by_id(company_id)
        if not company:
            return JsonResponse({'error': '公司不存在'}, status=404)
        
        json_str = json.dumps(company, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@csrf_exempt
@require_http_methods(["POST"])
def create_company(request):
    """创建新公司 - 对应 Spring 的 @PostMapping"""
    try:
        data = json.loads(request.body)
        company = company_service.create_company(data)
        
        return JsonResponse({
            'success': True,
            'message': '公司创建成功',
            'company_id': company['id']
        })
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': f'验证失败: {str(e)}'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'创建失败: {str(e)}'
        }, status=500)

@csrf_exempt
@require_http_methods(["PUT"])
def update_company(request, company_id):
    """更新公司 - 对应 Spring 的 @PutMapping("/{id}")"""
    try:
        data = json.loads(request.body)
        company = company_service.update_company(company_id, data)
        
        return JsonResponse({
            'success': True,
            'message': '公司更新成功',
            'company': company
        })
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': f'验证失败: {str(e)}'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'更新失败: {str(e)}'
        }, status=500)

@csrf_exempt
@require_http_methods(["DELETE"])
def delete_company(request, company_id):
    """删除公司 - 对应 Spring 的 @DeleteMapping("/{id}")"""
    try:
        success = company_service.delete_company(company_id)
        
        if success:
            return JsonResponse({
                'success': True,
                'message': '公司删除成功'
            })
        else:
            return JsonResponse({
                'success': False,
                'message': '公司删除失败'
            }, status=400)
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': f'验证失败: {str(e)}'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'删除失败: {str(e)}'
        }, status=500)

def search_companies(request):
    """搜索公司 - 对应 Spring 的 @GetMapping("/search")"""
    try:
        query = request.GET.get('q', '')
        industry = request.GET.get('industry', '')
        status = request.GET.get('status', '')
        region = request.GET.get('region', '')
        
        filters = {}
        if industry:
            filters['industry'] = industry
        if status:
            filters['status'] = status
        if region:
            filters['region'] = region
        
        companies = company_service.search_companies(query, filters)
        json_str = json.dumps({'companies': companies}, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def company_stats(request):
    """获取公司统计信息 - 对应 Spring 的 @GetMapping("/stats")"""
    try:
        stats = company_service.get_company_stats()
        json_str = json.dumps({
            'success': True,
            'data': stats
        }, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取统计信息失败: {str(e)}'
        }, status=500)

def company_summary(request):
    """获取公司摘要信息 - 对应 Spring 的 @GetMapping("/summary")"""
    try:
        summary = company_service.get_companies_summary()
        json_str = json.dumps({
            'success': True,
            'data': summary
        }, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取摘要信息失败: {str(e)}'
        }, status=500)

# 按条件获取公司的专用接口
def companies_by_industry(request, industry):
    """按行业获取公司 - 对应 Spring 的 @GetMapping("/industry/{industry}")"""
    try:
        companies = company_service.get_companies_by_industry(industry)
        json_str = json.dumps({'companies': companies}, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def companies_by_status(request, status):
    """按状态获取公司 - 对应 Spring 的 @GetMapping("/status/{status}")"""
    try:
        companies = company_service.get_companies_by_status(status)
        json_str = json.dumps({'companies': companies}, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def companies_by_region(request, region):
    """按地区获取公司 - 对应 Spring 的 @GetMapping("/region/{region}")"""
    try:
        companies = company_service.get_companies_by_region(region)
        json_str = json.dumps({'companies': companies}, ensure_ascii=False, default=str)
        return HttpResponse(json_str, content_type='application/json; charset=utf-8')
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

