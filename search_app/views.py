import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.views import View
from .utils import (
    search_business_info,
    search_business_info_async,
    get_business_batch,
    send_inquiry_emails,
    send_inquiry_emails_async,
    setup_agent,
    task_store,
    task_lock,
    test_smtp_connection
)
from datetime import datetime
import os


@method_decorator(csrf_exempt, name='dispatch')
class SearchView(View):
    """
    API接口：搜索企业信息 - 只需要产品名称参数(q)
    """

    def get(self, request):
        product_name = request.GET.get('q', '')

        if not product_name:
            return JsonResponse({
                "status": "error",
                "message": "缺少产品名称参数(q)"
            }, status=400)

        # 执行搜索
        result = search_business_info(product_name)
        return JsonResponse(result)

    def post(self, request):
        try:
            data = json.loads(request.body)
            product_name = data.get('q', '')

            if not product_name:
                return JsonResponse({
                    "status": "error",
                    "message": "缺少产品名称参数(q)"
                }, status=400)

            # 执行搜索
            result = search_business_info(product_name)
            return JsonResponse(result)

        except json.JSONDecodeError:
            return JsonResponse({
                "status": "error",
                "message": "无效的JSON数据"
            }, status=400)


@method_decorator(csrf_exempt, name='dispatch')
class AsyncSearchView(View):
    """
    API接口：异步搜索企业信息，返回任务ID
    """

    def post(self, request):
        try:
            data = json.loads(request.body)
            product_name = data.get('q', '')
            batch_size = data.get('batch_size', 6)

            if not product_name:
                return JsonResponse({
                    "status": "error",
                    "message": "缺少产品名称参数(q)"
                }, status=400)

            # 启动异步搜索任务
            task_id = search_business_info_async(product_name, batch_size)

            return JsonResponse({
                "status": "processing",
                "message": "搜索任务已启动",
                "task_id": task_id,
                "product_name": product_name
            })

        except json.JSONDecodeError:
            return JsonResponse({
                "status": "error",
                "message": "无效的JSON数据"
            }, status=400)


@method_decorator(csrf_exempt, name='dispatch')
class AsyncSearchBatchView(View):
    """
    API接口：获取异步搜索结果的指定批次
    """

    def get(self, request, task_id, batch_index):
        try:
            result = get_business_batch(task_id, int(batch_index))
            return JsonResponse(result)

        except Exception as e:
            return JsonResponse({
                "status": "error",
                "message": f"服务器错误: {str(e)}"
            }, status=500)


@method_decorator(csrf_exempt, name='dispatch')
class AsyncSearchStatusView(View):
    """
    API接口：获取异步搜索任务状态
    """

    def get(self, request, task_id):
        try:
            with task_lock:
                task = task_store.get(task_id)

            if not task:
                return JsonResponse({
                    "status": "error",
                    "message": "任务不存在或已过期"
                })

            status = task["status"]
            product_name = task["product_name"]

            if status == "processing":
                return JsonResponse({
                    "status": "processing",
                    "message": "任务正在处理中",
                    "product_name": product_name
                })
            elif status.startswith("error"):
                return JsonResponse({
                    "status": "error",
                    "message": status.split(":", 1)[1],
                    "product_name": product_name
                })
            elif status == "no_results":
                return JsonResponse({
                    "status": "no_results",
                    "message": "没有找到相关企业",
                    "product_name": product_name
                })
            else:  # completed
                return JsonResponse({
                    "status": "completed",
                    "message": "搜索已完成",
                    "product_name": product_name,
                    "total_batches": task["total_batches"],
                    "total_companies": task["total_companies"]
                })

        except Exception as e:
            return JsonResponse({
                "status": "error",
                "message": f"服务器错误: {str(e)}"
            }, status=500)


@method_decorator(csrf_exempt, name='dispatch')
class SendInquiryView(View):
    """
    API接口：发送询价邮件
    """

    def post(self, request):
        try:
            data = json.loads(request.body)
            product_name = data.get('product_name', '')

            if not product_name:
                return JsonResponse({
                    "status": "error",
                    "message": "缺少必要参数: product_name"
                }, status=400)

            # 发送询价邮件
            result = send_inquiry_emails(product_name)
            return JsonResponse(result)

        except json.JSONDecodeError:
            return JsonResponse({
                "status": "error",
                "message": "无效的JSON数据"
            }, status=400)


@method_decorator(csrf_exempt, name='dispatch')
class AsyncSendInquiryView(View):
    """
    API接口：异步发送询价邮件
    """

    def post(self, request):
        try:
            data = json.loads(request.body)
            product_name = data.get('product_name', '')

            if not product_name:
                return JsonResponse({
                    "status": "error",
                    "message": "缺少必要参数: product_name"
                }, status=400)

            # 启动异步邮件发送任务
            task_id = send_inquiry_emails_async(product_name)

            return JsonResponse({
                "status": "processing",
                "message": "邮件发送任务已启动",
                "task_id": task_id,
                "product_name": product_name
            })

        except json.JSONDecodeError:
            return JsonResponse({
                "status": "error",
                "message": "无效的JSON数据"
            }, status=400)


@method_decorator(csrf_exempt, name='dispatch')
class AsyncSendInquiryStatusView(View):
    """
    API接口：获取异步邮件发送任务状态
    """

    def get(self, request, task_id):
        try:
            with task_lock:
                task = task_store.get(task_id)

            if not task:
                return JsonResponse({
                    "status": "error",
                    "message": "任务不存在或已过期"
                })

            status = task["status"]
            product_name = task["product_name"]

            if status == "processing":
                return JsonResponse({
                    "status": "processing",
                    "message": "邮件发送中",
                    "product_name": product_name,
                    "sent_count": task["sent_count"],
                    "failed_count": task["failed_count"]
                })
            elif status.startswith("error"):
                return JsonResponse({
                    "status": "error",
                    "message": status.split(":", 1)[1],
                    "product_name": product_name
                })
            elif status == "no_companies":
                return JsonResponse({
                    "status": "no_companies",
                    "message": "没有找到相关企业",
                    "product_name": product_name
                })
            else:  # completed
                return JsonResponse({
                    "status": "completed",
                    "message": "邮件发送已完成",
                    "product_name": product_name,
                    "sent_count": task["sent_count"],
                    "failed_count": task["failed_count"],
                    "sent_details": task["sent_details"],
                    "failed_details": task["failed_details"]
                })

        except Exception as e:
            return JsonResponse({
                "status": "error",
                "message": f"服务器错误: {str(e)}"
            }, status=500)


@method_decorator(csrf_exempt, name='dispatch')
class HealthCheckView(View):
    """
    API健康检查接口 - 更新版本，包含SMTP连接测试
    """

    def get(self, request):
        try:
            # 检查Agent是否已初始化
            setup_agent()

            # 检查邮件相关的环境变量是否已设置
            missing_vars = []
            if not os.getenv("MAIL_USER"):
                missing_vars.append("MAIL_USER")
            if not os.getenv("MAIL_PASS"):
                missing_vars.append("MAIL_PASS")
            if not os.getenv("MAIL_SENDER"):
                missing_vars.append("MAIL_SENDER")

            # 测试SMTP连接
            smtp_connected = test_smtp_connection()

            status = "healthy" if not missing_vars and smtp_connected else "unhealthy"
            message = "API服务正常运行" if not missing_vars and smtp_connected else f"服务异常: "

            if missing_vars:
                message += f"缺少环境变量: {', '.join(missing_vars)}. "
            if not smtp_connected:
                message += "SMTP连接失败. "

            return JsonResponse({
                "status": status,
                "message": message,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "sender_info": {
                    "name": os.getenv("SENDER_NAME", "张三"),
                    "company": os.getenv("SENDER_COMPANY", "ABC公司"),
                    "phone": os.getenv("SENDER_PHONE", "13800138000")
                },
                "smtp_connected": smtp_connected,
                "missing_vars": missing_vars
            })

        except Exception as e:
            return JsonResponse({
                "status": "unhealthy",
                "message": f"API服务异常: {str(e)}",
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "smtp_connected": False
            }, status=500)


@method_decorator(csrf_exempt, name='dispatch')
class IndexView(View):
    """
    首页，提供API使用说明
    """

    def get(self, request):
        return JsonResponse({
            "message": "企业信息搜索与邮件发送API",
            "sender_info": {
                "name": os.getenv("SENDER_NAME", "张三"),
                "company": os.getenv("SENDER_COMPANY", "ABC公司"),
                "phone": os.getenv("SENDER_PHONE", "13800138000")
            },
            "endpoints": {
                "GET /api/search?q=产品名称": "搜索产品相关的企业信息",
                "POST /api/search": "通过JSON body搜索企业信息",
                "POST /api/async_search": "异步搜索企业信息",
                "GET /api/async_search/<task_id>/batch/<batch_index>": "获取异步搜索结果的指定批次",
                "GET /api/async_search/<task_id>/status": "获取异步搜索任务状态",
                "POST /api/send_inquiry": "发送询价邮件",
                "POST /api/async_send_inquiry": "异步发送询价邮件",
                "GET /api/async_send_inquiry/<task_id>/status": "获取异步邮件发送任务状态",
                "GET /api/health": "检查API服务状态"
            },
            "examples": {
                "search": {
                    "GET": "/api/search?q=螺丝",
                    "POST": '{"q": "螺丝"}'
                },
                "async_search": {
                    "POST": '{"q": "螺丝", "batch_size": 6}'
                },
                "send_inquiry": {
                    "POST": '{"product_name": "螺丝"}'
                },
                "async_send_inquiry": {
                    "POST": '{"product_name": "螺丝"}'
                }
            }
        })