import hashlib
import tempfile
import time
from typing import List

from django.utils import timezone
from requests import session
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from django.http import StreamingHttpResponse
from django.http import JsonResponse
import os
import json
import re


# 导入权限装饰器
from user.index.decorators.permission_decorators import require_permission, require_role

# 导入ContractAgent服务
from user.ContractAgent.service.agent_service import ContractAgent
from user.ContractAgent.tools.pdf_ocr_tool import ContractRiskAnalyzer, DocumentTextExtractor, DocumentComparator
from user.ContractAgent.service.agent_pipeline import run_contract_pipeline
from user.ContractAgent.tools.llm_client import LLMClient, build_chat_messages
from user.ContractAgent.tools.prompts import system_contract_analysis, llm_suggestion_prompt, llm_suggestion_for_one_risk_prompt
from user.ContractAgent.models.history_model import ContractAssessmentSession

import logging
logger = logging.getLogger(__name__)


# 统一时间格式化：返回给前端统一使用 '%Y-%m-%d-%H-%M'
def fmt(dt):
    try:
        if isinstance(dt, str):
            return dt
        d = dt
        try:
            d = timezone.localtime(dt) if hasattr(timezone, 'localtime') else dt
        except Exception:
            d = dt
        return d.strftime('%Y-%m-%d-%H-%M')
    except Exception:
        try:
            return timezone.localtime().strftime('%Y-%m-%d-%H-%M')
        except Exception:
            return ''



def _normalize_level(level: str) -> str:
    if not level:
        return 'low'
    level = str(level).lower()
    if level in ('high', 'medium', 'low'):
        return level
    if level == 'high_risk':
        return 'high'
    if level == 'medium_risk':
        return 'medium'
    if level == 'low_risk':
        return 'low'
    return 'low'


def _format_risks(result: dict) -> dict:
    risks = result.get('risks', []) if isinstance(result, dict) else []
    formatted = []
    for r in risks:
        try:
            item = {
                'page': r.get('page'),
                'start': r.get('start'),
                'end': r.get('end'),
                'level': _normalize_level(r.get('level')),
                'desc': r.get('desc') or r.get('rule_name') or ''
            }
            text_val = r.get('text')
            if text_val:
                item['text'] = text_val
            # 附加建议（高级分析生成）
            if r.get('suggestion'):
                item['suggestion'] = r.get('suggestion')
            formatted.append(item)
        except Exception:
            continue
    return {'risks': formatted}


@api_view(['GET'])
@permission_classes([AllowAny])
def get_time(request):
    # 与创建会话时保持一致：优先使用传入的 user_id，其次使用登录用户，最后 anonymous
    user_id = request.GET.get('user_id') or request.POST.get('user_id') or getattr(request.user, 'id', None) or 'anonymous'
    at = ContractAgent.select_at_time(user_id)
    cp = ContractAgent.select_cp_time(user_id)
    up = ContractAgent.select_up_time(user_id)
    return Response({
        'at': at,
        'cp': cp,
        'up': up,

        })


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def sessions(request):
    """
    - POST /contract/sessions/ : 创建会话，立刻返回 session_id
    - GET  /contract/sessions/ : 获取会话列表（按 user_id 过滤）
    """
    try:
        if request.method == 'POST':
            # 创建会话
            user_id = request.POST.get('user_id') or getattr(request.user, 'id', None) or 'anonymous'
            print(user_id)
            session_title = request.POST.get('session_title') or request.data.get('session_title') if hasattr(request, 'data') else None
            original_file_name = request.POST.get('original_file_name') or request.data.get('original_file_name') if hasattr(request, 'data') else None

            sess = ContractAssessmentSession(
                user_id=str(user_id),
                session_title=session_title or None,
                original_file_name=original_file_name or None,
                status=ContractAssessmentSession.Status.COMPLETED,
                session_data={"messages": [], "meta": {"type": "chat"}}
            )
            sess.save()
            print("这是你的user_id",sess.user_id)

            return Response({
                "code": 200,
                "message": "会话创建成功",
                "data": {
                    "session_id": str(sess.id),
                    "session_title": sess.session_title,
                    "created_at": fmt(sess.created_at),
                }
            }, status=status.HTTP_200_OK)

        # GET: 列表
        user_id = request.GET.get('user_id') or getattr(request.user, 'id', None) or 'anonymous'
        qs = ContractAssessmentSession.objects.filter(user_id=str(user_id)).order_by('-created_at')

        items = []
        for s in qs[:200]:  # 限制最多200条，必要时做分页
            msgs = (s.session_data or {}).get('messages', []) if isinstance(s.session_data, dict) else []
            last_preview = (msgs[-1].get('content')[:120] if msgs and isinstance(msgs[-1], dict) else '')
            items.append({
                'session_id': str(s.id),
                'session_title': s.session_title,
                'status': s.status,
                'created_at': fmt(s.created_at),
                'updated_at': fmt(s.updated_at),
                'message_count': len(msgs),
                'last_message_preview': last_preview,
            })

        return Response({
            'code': 200,
            'message': '获取成功',
            'data': items
        }, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({"code": 500, "message": f"服务器错误: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([AllowAny])
def session_messages(request, session_id: str):
    """GET /contract/sessions/{id}/messages/ 返回消息历史，支持分页（offset/limit）"""
    try:
        try:
            sess = ContractAssessmentSession.objects.get(id=session_id)
        except ContractAssessmentSession.DoesNotExist:
            return Response({"code": 404, "message": "会话不存在"}, status=status.HTTP_404_NOT_FOUND)

        # 解析分页参数，支持 limit=all/-1 返回全部
        try:
            offset_param = request.GET.get('offset', '0')
            limit_param = (request.GET.get('limit', '200') or '200').strip().lower()
            offset = int(offset_param)
            if limit_param in ('all', '-1', 'max'):
                limit = None  # 表示全部
            else:
                limit = int(limit_param)
                if limit > 500:
                    limit = 500
        except Exception:
            offset, limit = 0, 200

        messages_list = (sess.session_data or {}).get('messages', [])
        if offset < 0:
            offset = 0
        if limit is None:
            slice_list = messages_list[offset:]
            limit_out = 'all'
        else:
            slice_list = messages_list[offset: offset + limit]
            limit_out = limit
        return Response({
            'code': 200,
            'message': '获取成功',
            'data': slice_list,
            'paging': {
                'offset': offset,
                'limit': limit_out,
                'total': len(messages_list),
                'returned': len(slice_list)
            }
        }, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({"code": 500, "message": f"服务器错误: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)




@api_view(['POST'])
@permission_classes([AllowAny])
def compare_pdfs(request):
    """
    PDF文档比较接口

    接收两个PDF文件，返回比较结果
    """
    try:
        # 检查请求中是否包含文件
        if 'file1' not in request.FILES or 'file2' not in request.FILES:
            return Response({
                "code": 400,
                "message": "请提供两个PDF文件(file1和file2)"
            }, status=status.HTTP_400_BAD_REQUEST)

        file1 = request.FILES['file1']
        file2 = request.FILES['file2']

        # 检查文件类型
        if not file1.name.lower().endswith('.pdf') or not file2.name.lower().endswith('.pdf'):
            return Response({
                "code": 400,
                "message": "只支持PDF文件格式"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 创建临时文件保存上传的PDF
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as temp_file1:
            for chunk in file1.chunks():
                temp_file1.write(chunk)
            temp_file1_path = temp_file1.name

        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as temp_file2:
            for chunk in file2.chunks():
                temp_file2.write(chunk)
            temp_file2_path = temp_file2.name

        try:
            # 初始化文档提取器和比较器
            extractor = DocumentTextExtractor()
            comparator = DocumentComparator(extractor)

            # 比较文档
            result = comparator.compare_documents(temp_file1_path, temp_file2_path)



            # 清理临时文件
            os.unlink(temp_file1_path)
            os.unlink(temp_file2_path)

            if result['success']:
                return Response({
                    "code": 200,
                    "message": "PDF比较成功",
                    "data": result
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "code": 500,
                    "message": "PDF比较失败",
                    "error": result.get('error', '未知错误')
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        except Exception as e:
            # 确保临时文件被清理
            if os.path.exists(temp_file1_path):
                os.unlink(temp_file1_path)
            if os.path.exists(temp_file2_path):
                os.unlink(temp_file2_path)

            return Response({
                "code": 500,
                "message": f"处理PDF时发生错误: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器内部错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)






@api_view(['POST'])
@permission_classes([AllowAny])
def contract_chat_stream(request):
    """
    根据已存在的合同会话继续对话（SSE）。
    请求参数：session_id, message
    事件：
      - message: 状态/提示
      - chat: 聊天内容增量
      - result: 最终整段回复
    """
    try:
        raw_msg = request.POST.get('message') or (getattr(request, 'data', {}) or {}).get('message') or ''
        session_id = request.POST.get('session_id') or (getattr(request, 'data', {}) or {}).get('session_id')

        # 兼容从 message 中解析 session_id 的场景
        extracted_sid = None
        user_msg = raw_msg
        if not session_id:
            # 1) 尝试 message 为 JSON：{"session_id":"...","text":"..."}
            try:
                payload = json.loads(raw_msg) if isinstance(raw_msg, str) else None
                if isinstance(payload, dict):
                    extracted_sid = payload.get('session_id') or payload.get('sid')
                    user_msg = payload.get('text') or payload.get('message') or ''
            except Exception:
                extracted_sid = None
            # 2) 尝试正则从字符串中提取 UUID
            if not extracted_sid and isinstance(raw_msg, str) and raw_msg:
                m = re.search(r'session_id\"?\s*:\s*\"([0-9a-fA-F\-]{36})\"', raw_msg) or \
                    re.search(r'\b([0-9a-fA-F]{8}\-[0-9a-fA-F]{4}\-[0-9a-fA-F]{4}\-[0-9a-fA-F]{4}\-[0-9a-fA-F]{12})\b', raw_msg)
                if m:
                    extracted_sid = m.group(1)
                    try:
                        user_msg = re.sub(re.escape(m.group(0)), '', raw_msg).strip()
                    except Exception:
                        user_msg = raw_msg
            session_id = extracted_sid

        if not session_id:
            return Response({"code": 400, "message": "缺少 session_id"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            session_instance = ContractAssessmentSession.objects.get(id=session_id)
        except ContractAssessmentSession.DoesNotExist:
            return Response({"code": 404, "message": "会话不存在"}, status=status.HTTP_404_NOT_FOUND)

        def sse_event(event: str, data: str) -> str:
            lines = data.splitlines() or ['']
            payload = [f"event: {event}\n"]
            payload += [f"data: {line}\n" for line in lines]
            payload.append("\n")
            return ''.join(payload)

        def stream_generator():
            try:
                # 初始填充，触发浏览器立即渲染
                yield ':' + (' ' * 2048) + "\n\n"
                yield 'retry: 500\n\n'

                start_msg = '开始继续对话...'
                yield sse_event('message', start_msg)

                # 使用 LangGraph 聊天小图进行上下文构建与流式回答
                from user.ContractAgent.service.chat_pipeline import run_contract_chat_pipeline

                def cb(ev, data):
                    try:
                        yield sse_event(ev, str(data))
                    except Exception:
                        pass

                # 通过闭包/生成器桥接回调与 SSE 流
                chunks: List[str] = []
                def stream_cb(ev, piece):
                    chunks.append(str(piece))

                # 调用聊天流水线（内部会把 user/ai 消息写入会话）
                out = run_contract_chat_pipeline(session_id=str(session_instance.id), user_msg=user_msg or '', stream_cb=lambda ev, d: (chunks.append(str(d)), None))
                # 逐条把累计的片段推给前端
                for c in chunks:
                    yield sse_event('chat', c)

                final_payload = json.dumps({
                    'code': 200,
                    'message': '对话完成',
                    'data': {
                        'content': out.get('content',''),
                        'session_id': str(session_instance.id),
                        'sources': out.get('sources',[])
                    }
                }, ensure_ascii=False)
                yield sse_event('result', final_payload)
            except Exception as e:
                err = json.dumps({'code': 500, 'message': f'对话出错: {str(e)}'}, ensure_ascii=False)
                yield sse_event('result', err)

        response = StreamingHttpResponse(stream_generator(), content_type='text/event-stream; charset=utf-8')
        response['Cache-Control'] = 'no-cache, no-transform'
        response['X-Accel-Buffering'] = 'no'
        return response
    except Exception as e:
        return Response({"code": 500, "message": f"服务器错误: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['DELETE'])
@permission_classes([AllowAny])
def delete_session(request, session_id: str):
    """
    根据会话ID删除历史记录。
    所有权校验：
      - 若用户已登录，则要求 session.user_id == str(request.user.id)
      - 未登录则需要提供 user_id（query 或 body），并且与 session.user_id 一致
    """
    try:
        try:
            req_uid = getattr(request.user, 'id', None)
        except Exception:
            req_uid = None

        provided_uid = request.GET.get('user_id') or request.data.get('user_id') or request.POST.get('user_id')

        result = ContractAgent.delete_session_by_id(
            session_id=session_id,
            request_user_id=req_uid,
            provided_user_id=provided_uid,
        )

        if not result.get('success'):
            code = result.get('code', 500)
            return Response({"code": code, "message": result.get('message', '失败')}, status=code)

        return Response(result, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({"code": 500, "message": f"服务器错误: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
@require_permission('合同分析')
def analyze_contract(request):
    """
    合同风险分析接口
    需要权限：合同分析
    """
    try:
        # 获取上传的PDF文件
        pdf_file = request.FILES.get('contract_file')

        if not pdf_file:
            return Response({
                "code": 400,
                "message": "请上传合同PDF文件"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 检查文件类型
        if not pdf_file.name.lower().endswith('.pdf'):
            return Response({
                "code": 400,
                "message": "只支持PDF格式文件"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 保存文件到临时目录
        temp_dir = 'temp_contracts'
        os.makedirs(temp_dir, exist_ok=True)
        file_path = os.path.join(temp_dir, pdf_file.name)

        with open(file_path, 'wb+') as destination:
            for chunk in pdf_file.chunks():
                destination.write(chunk)

        # 使用ContractRiskAnalyzer进行分析
        analyzer = ContractRiskAnalyzer()
        result = analyzer.analyze_contract_pdf(file_path)

        # 清理临时文件
        try:
            os.remove(file_path)
        except:
            pass

        if result['success']:
            return Response({
                "code": 200,
                "message": "合同分析完成",
                "data": _format_risks(result)
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                "code": 500,
                "message": f"合同分析失败: {result['error']}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([AllowAny])
# @require_permission('合同分析')
# @require_role('admin')  # 只有管理员可以使用高级分析
def advanced_contract_analysis(request):
    """
    高级合同分析接口（使用AI模型）
    需要权限：合同分析 + 管理员角色
    """
    file_path = None

    try:
        # 获取上传的PDF文件
        pdf_file = request.FILES.get('contract_file')

        if not pdf_file:
            return Response({
                "code": 400,
                "message": "请上传合同PDF文件"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 保存文件到临时目录
        temp_dir = 'temp_contracts'
        os.makedirs(temp_dir, exist_ok=True)
        file_path = os.path.join(temp_dir, pdf_file.name)

        with open(file_path, 'wb+') as destination:
            for chunk in pdf_file.chunks():
                destination.write(chunk)

        # 使用优化的分析流程
        try:
            # 第一步：基础规则分析
            analyzer = ContractRiskAnalyzer()
            basic_result = analyzer.analyze_contract(file_path)

            if not basic_result['success']:
                return Response({
                    "code": 500,
                    "message": f"基础分析失败: {basic_result.get('error', '未知错误')}"
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # 第二步：尝试高级分析（如果失败则回退到基础分析）
            try:
                result = run_contract_pipeline(file_path, analysis_type='advanced')
                formatted_result = _format_risks(result)
                message = "高级合同分析完成"
            except Exception as e:
                # 回退到基础分析
                formatted_result = _format_risks(basic_result)
                message = f"高级分析失败，使用基础分析结果: {str(e)}"

            return Response({
                "code": 200,
                "message": message,
                "data": formatted_result
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "code": 500,
                "message": f"分析过程出错: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    finally:
        # 清理临时文件
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_permission('查看分析历史')
def get_analysis_history(request):
    """
    获取用户的分析历史
    需要权限：查看分析历史
    """
    try:
        user_id = request.user.id

        # 这里可以从数据库获取用户的分析历史
        # 暂时返回示例数据
        history_data = [
            {
                'id': 1,
                'contract_name': '示例合同1.pdf',
                'analysis_date': '2024-01-15',
                'risk_level': 'medium',
                'risk_score': 65
            },
            {
                'id': 2,
                'contract_name': '示例合同2.pdf',
                'analysis_date': '2024-01-14',
                'risk_level': 'low',
                'risk_score': 25
            }
        ]

        return Response({
            "code": 200,
            "message": "获取成功",
            "data": history_data
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_role('admin')
def get_analysis_statistics(request):
    """
    获取分析统计信息（管理员功能）
    需要权限：管理员角色
    """
    try:
        # 这里可以统计所有用户的分析数据
        statistics = {
            'total_analyses': 150,
            'high_risk_contracts': 15,
            'medium_risk_contracts': 45,
            'low_risk_contracts': 90,
            'average_risk_score': 35.5
        }

        return Response({
            "code": 200,
            "message": "获取成功",
            "data": statistics
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([AllowAny])
def advanced_contract_analysis(request):
    """
    高级合同分析接口（使用AI模型）
    需要权限：合同分析 + 管理员角色
    """
    file_path = None

    try:
        # 获取上传的PDF文件
        pdf_file = request.FILES.get('contract_file')

        if not pdf_file:
            return Response({
                "code": 400,
                "message": "请上传合同PDF文件"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 保存文件到临时目录
        temp_dir = 'temp_contracts'
        os.makedirs(temp_dir, exist_ok=True)
        file_path = os.path.join(temp_dir, pdf_file.name)

        with open(file_path, 'wb+') as destination:
            for chunk in pdf_file.chunks():
                destination.write(chunk)

        # 使用优化的分析流程
        try:
            # 第一步：基础规则分析
            analyzer = ContractRiskAnalyzer()
            basic_result = analyzer.analyze_contract(file_path)

            if not basic_result['success']:
                return Response({
                    "code": 500,
                    "message": f"基础分析失败: {basic_result.get('error', '未知错误')}"
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # 第二步：尝试高级分析（如果失败则回退到基础分析）
            try:
                result = run_contract_pipeline(file_path, analysis_type='advanced')
                formatted_result = _format_risks(result)
                message = "高级合同分析完成"
            except Exception as e:
                # 回退到基础分析
                formatted_result = _format_risks(basic_result)
                message = f"高级分析失败，使用基础分析结果: {str(e)}"

            return Response({
                "code": 200,
                "message": message,
                "data": formatted_result
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "code": 500,
                "message": f"分析过程出错: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    finally:
        # 清理临时文件
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_permission('查看分析历史')
def get_analysis_history(request):
    """
    获取用户的分析历史
    需要权限：查看分析历史
    """
    try:
        user_id = request.user.id

        # 这里可以从数据库获取用户的分析历史
        # 暂时返回示例数据
        history_data = [
            {
                'id': 1,
                'contract_name': '示例合同1.pdf',
                'analysis_date': '2024-01-15',
                'risk_level': 'medium',
                'risk_score': 65
            },
            {
                'id': 2,
                'contract_name': '示例合同2.pdf',
                'analysis_date': '2024-01-14',
                'risk_level': 'low',
                'risk_score': 25
            }
        ]

        return Response({
            "code": 200,
            "message": "获取成功",
            "data": history_data
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@require_role('admin')
def get_analysis_statistics(request):
    """
    获取分析统计信息（管理员功能）
    需要权限：管理员角色
    """
    try:
        # 这里可以统计所有用户的分析数据
        statistics = {
            'total_analyses': 150,
            'high_risk_contracts': 15,
            'medium_risk_contracts': 45,
            'low_risk_contracts': 90,
            'average_risk_score': 35.5
        }

        return Response({
            "code": 200,
            "message": "获取成功",
            "data": statistics
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([AllowAny])
def advanced_contract_analysis_stream(request):
    """
    自动分流（分析/对比）的流式SSE：
    - event: message -> 进度/提示
    - event: preview/preview_continue -> 仅分析分支用于预览大结果
    - event: suggestion -> 仅分析分支逐条建议
    - event: result -> 最终结果（增加 intent 字段）
    """
    from user.ContractAgent.service.agent_pipeline import run_contract_auto_pipeline, detect_intent_label

    file_path = None
    file_path2 = None
    session_instance = None
    user_id = request.POST.get('user_id', 'anonymous')
    query = request.POST.get('query') or request.POST.get('message') or (getattr(request, 'data', {}) or {}).get('query') or ''
    started_at = timezone.now()
    try:
        pdf_file = request.FILES.get('contract_file') or request.FILES.get('file1')
        pdf_file2 = request.FILES.get('contract_file2') or request.FILES.get('file2')

        if not pdf_file:
            return Response({
                "code": 400,
                "message": "请至少上传第一份合同PDF文件"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 先本地判意图，加速且关键词优先
        fast_intent = detect_intent_label(query)

        # 复用已有会话或创建新会话
        sid = request.POST.get('session_id') or (getattr(request, 'data', {}) or {}).get('session_id')
        if sid:
            try:
                session_instance = ContractAssessmentSession.objects.get(id=sid)
                session_instance.status = ContractAssessmentSession.Status.PROCESSING
                if not session_instance.original_file_name:
                    session_instance.original_file_name = pdf_file.name
                session_instance.save()
            except ContractAssessmentSession.DoesNotExist:
                return Response({"code": 404, "message": "会话不存在"}, status=status.HTTP_404_NOT_FOUND)
        else:
            session_instance = ContractAssessmentSession(
                user_id=user_id,
                original_file_name=pdf_file.name,
                status=ContractAssessmentSession.Status.PROCESSING,
                session_data={},
            )
            session_instance.save()

        # 记录用户上传文件的操作
        session_instance.add_message('user', f'上传合同文件: {pdf_file.name}', context={'action': 'file_upload'})
        if pdf_file2:
            session_instance.add_message('user', f'上传第二份合同文件: {pdf_file2.name}', context={'action': 'file_upload_2'})

        # 记录用户输入的 query/问题
        if query:
            try:
                session_instance.add_message('user', f'用户问题: {query}', context={'action': 'query'})
            except Exception:
                pass

        temp_dir = 'temp_contracts'
        os.makedirs(temp_dir, exist_ok=True)
        file_path = os.path.join(temp_dir, pdf_file.name)
        with open(file_path, 'wb+') as destination:
            for chunk in pdf_file.chunks():
                destination.write(chunk)
        if pdf_file2:
            file_path2 = os.path.join(temp_dir, pdf_file2.name)
            with open(file_path2, 'wb+') as destination:
                for chunk in pdf_file2.chunks():
                    destination.write(chunk)

        def sse_event(event: str, data: str) -> str:
            lines = data.splitlines() or ['']
            payload = [f"event: {event}\n"]
            payload += [f"data: {line}\n" for line in lines]
            payload.append("\n")
            return ''.join(payload)

        def stream_generator():
            nonlocal file_path, file_path2
            success = False
            error_str_for_log = None
            try:
                yield sse_event('message', '合同小助手正在思考中...')

                # 先用快速意图，必要时再跑图
                intent = fast_intent
                auto = None
                if intent == 'compare' and not file_path2:
                    # 用户说对比但只传了一个文件，降级为分析
                    intent = 'analyze'
                if intent not in ('compare','analyze'):
                    intent = 'analyze'
                if intent == 'compare':
                    # 直接做对比（不跑完整图，提速）
                    comparator = DocumentComparator(extractor=DocumentTextExtractor())
                    comparison = comparator.compare_documents(file_path, file_path2)
                    auto = {'intent': 'compare', 'comparison': comparison}
                else:
                    # 再跑自动图以复用分析节点
                    auto = run_contract_auto_pipeline(
                        query=query or '',
                        file_path=file_path,
                        file_path2=file_path2,
                        analysis_type='advanced',
                        skip_suggestions=True,
                        disable_merge=(str(request.GET.get('merge') or '').lower() in ('off', '0', 'false', 'no'))
                    )
                intent = (auto.get('intent') or intent or 'analyze').lower()
                if intent == 'compare':
                    yield sse_event('message', '检测为合同对比，将执行差异比较...')
                    session_instance.add_message('ai', '检测为合同对比')

                    comparison = auto.get('comparison') or {}
                    # 写入会话
                    sdata = session_instance.session_data or {}
                    sdata['comparison'] = comparison
                    session_instance.session_data = sdata
                    session_instance.session_title = (session_instance.session_title or f"{pdf_file.name} 对比报告")
                    session_instance.status = ContractAssessmentSession.Status.COMPLETED
                    session_instance.completed_at = timezone.localtime()
                    session_instance.save()

                    final_payload = json.dumps({
                        'code': 200,
                        'intent': 'compare',
                        'message': '合同对比完成',
                        'data': comparison,
                        'session_id': str(session_instance.id)
                    }, ensure_ascii=False)
                    yield sse_event('result', final_payload)
                    success = True
                else:
                    # 分析分支：保留细粒度流式体验
                    yield sse_event('message', '开始执行合同分析...')
                    session_instance.add_message('ai', '开始执行合同分析...')

                    # 提取文本
                    yield sse_event('message', '正在提取PDF文本内容...')
                    analyzer = ContractRiskAnalyzer()
                    text_result = analyzer.text_extractor.extract_text(file_path)
                    pages = text_result.get('pages', []) if isinstance(text_result, dict) else []
                    combined_text = "\n\n".join([p.get('text', '') for p in pages])[:4000]
                    yield sse_event('message', f'文本提取完成，共{len(pages)}页，总长度{len(combined_text)}字符')
                    try:
                        session_instance.add_message('ai', f'文本提取完成，共{len(pages)}页，总长度{len(combined_text)}字符')
                    except Exception:
                        pass

                    # 风险识别思考流（流式输出）
                    try:
                        yield sse_event('message', '开始风险识别思考流...')
                        think_client = LLMClient(log_prompts=False, max_tokens=1024, timeout=90, prefer_http=True)
                        think_user = (
                            '请先用【思考】分步骤说明如何从合同文本中识别风险（关键特征、定位方法、判定标准等），随后会输出JSON，但本阶段仅需输出思考文本。\n\n合同文本（节选）：\n' + combined_text[:2000]
                        )
                        think_messages = build_chat_messages(system_contract_analysis(), think_user)
                        _think_buf = []
                        for tchunk in think_client.chat_stream(think_messages):
                            if not tchunk:
                                continue
                            seg = str(tchunk)
                            _think_buf.append(seg)
                            # 实时给前端
                            yield sse_event('risk_think', seg)
                        # 将思考全文也写入会话，便于历史查看
                        try:
                            full_think = ''.join(_think_buf)
                            session_instance.add_message('ai', full_think, context={'action': 'risk_think'})
                        except Exception:
                            pass
                        yield sse_event('message', '风险识别思考流结束')
                    except Exception as te:
                        yield sse_event('message', f'[提示] 风险识别思考流异常: {str(te)}，已跳过')

                    # LangGraph 高级流水线（仅 risks，不含建议，后续逐条生成）
                    advanced_result = run_contract_pipeline(
                        file_path,
                        analysis_type='advanced',
                        skip_suggestions=True,
                        disable_merge=(str(request.GET.get('merge') or '').lower() in ('off', '0', 'false', 'no'))
                    )
                    formatted = _format_risks(advanced_result)

                    # 将本次分析结果摘要也记录进 messages，便于“获取记录”接口完整展示
                    try:
                        session_instance.add_message('ai', json.dumps({'type': 'analysis_summary', 'data': formatted}, ensure_ascii=False), context={'action': 'analysis_summary'})
                    except Exception:
                        pass

                    final_payload = json.dumps({
                        'code': 200,
                        'intent': 'analyze',
                        'message': '高级合同分析完成',
                        'data': formatted,
                        'session_id': str(session_instance.id)
                    }, ensure_ascii=False)

                    # 预览/分片
                    if len(final_payload) > 8000:
                        yield sse_event('message', '分析结果较大，分片预览...')
                        chunk_size = 4000
                        for i in range(0, len(final_payload), chunk_size):
                            chunk = final_payload[i:i + chunk_size]
                            yield sse_event('preview' if i == 0 else 'preview_continue', chunk)
                    else:
                        yield sse_event('preview', final_payload)

                    # 逐条建议（与原逻辑一致）
                    try:
                        yield sse_event('message', '开始逐条生成建议...')
                        client = LLMClient(log_prompts=False, max_tokens=768, timeout=120, prefer_http=True)
                        risks_list = list(formatted.get('risks', []))
                        for idx, item in enumerate(risks_list):
                            risk_desc = item.get('desc') or ''
                            risk_text = item.get('text') or ''
                            messages = build_chat_messages(
                                system_contract_analysis(),
                                llm_suggestion_for_one_risk_prompt(risk_desc, risk_text, combined_text)
                            )
                            suggestion = ''
                            for attempt in range(2):
                                try:
                                    resp = client.chat(messages)
                                    if resp.get('success'):
                                        suggestion = (resp.get('content') or '').strip()
                                except Exception:
                                    suggestion = ''
                                if suggestion:
                                    break
                                time.sleep(0.3)
                            if not suggestion:
                                suggestion = '修改方向：细化权责与量化指标；示例条款：明确参数/流程；控制点：设验收与违约联动。'
                            item['suggestion'] = suggestion
                            yield sse_event('suggestion', json.dumps({'index': idx, 'suggestion': suggestion}, ensure_ascii=False))

                        # 写入会话
                        sdata = session_instance.session_data or {}
                        sdata['analysis_result'] = {
                            'code': 200,
                            'message': '高级合同分析完成',
                            'data': {'risks': risks_list}
                        }
                        session_instance.session_data = sdata
                        session_instance.session_title = f"{pdf_file.name} - 高级分析报告"
                        session_instance.status = ContractAssessmentSession.Status.COMPLETED
                        session_instance.completed_at = timezone.localtime()
                        session_instance.save()

                        # 最终 result
                        final_with_sugg = json.dumps({
                            'code': 200,
                            'intent': 'analyze',
                            'message': '高级合同分析完成',
                            'data': {'risks': risks_list},
                            'session_id': str(session_instance.id)
                        }, ensure_ascii=False)
                        yield sse_event('result', final_with_sugg)
                        success = True
                    except Exception as e:
                        yield sse_event('message', f'[警告] 生成建议时出现问题: {str(e)}')

            except Exception as e:
                error_str_for_log = str(e)
                yield sse_event('result', json.dumps({'code': 500, 'message': f'处理出错: {str(e)}', 'data': {}}, ensure_ascii=False))
            finally:
                # 清理临时文件
                for p in [file_path, file_path2]:
                    if p and os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass
                # 记录历史与使用次数
                try:
                    status_code = 200 if success else 500
                    response_data = {'intent': intent} if success else {'error': error_str_for_log or 'unknown'}
                    history_id = ContractAgent.record_api_history(
                        request=request,
                        api_code='contract.advanced_analysis.stream',
                        user_id=str(user_id),
                        status_code=status_code,
                        response_data=response_data,
                        started_at=fmt(timezone.now()),
                        finished_at=fmt(timezone.now()),
                    )
                    if history_id and session_instance:
                        ContractAgent.link_history_and_increment_usage(
                            session_id=str(session_instance.id),
                            api_history_id=history_id,
                            user_id=str(user_id),
                            api_code='contract.advanced_analysis.stream',
                            now_dt=fmt(timezone.now()),
                        )
                except Exception:
                    pass

        response = StreamingHttpResponse(stream_generator(), content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        return response

    except Exception as e:
        for p in [file_path, file_path2]:
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass
        if session_instance:
            session_instance.add_message('ai', f'服务器错误: {str(e)}', analysis={'error': str(e)})
            session_instance.status = ContractAssessmentSession.Status.FAILED
            session_instance.session_data = {"error": str(e), "timestamp": fmt(timezone.localtime())}
            session_instance.save()
        return Response({"code": 500, "message": f"服务器错误: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        response = StreamingHttpResponse(stream_generator(), content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'  # 兼容部分反向代理
        return response

    except Exception as e:
        # 清理临时文件
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass
        if session_instance:
            # 记录错误信息
            session_instance.add_message('ai', f'服务器错误: {str(e)}', analysis={'error': str(e)})
            session_instance.status = ContractAssessmentSession.Status.FAILED
            session_instance.session_data = {
                "error": str(e),
                "timestamp": fmt(timezone.localtime())
            }
            session_instance.save()

        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)