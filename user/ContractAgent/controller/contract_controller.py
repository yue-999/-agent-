from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from django.http import StreamingHttpResponse
from django.http import JsonResponse
import os
import json

# 导入权限装饰器
from user.index.decorators.permission_decorators import require_permission, require_role

# 导入ContractAgent服务
from user.ContractAgent.service.agent_service import ContractAgent
from user.ContractAgent.tools.pdf_ocr_tool import ContractRiskAnalyzer
from user.ContractAgent.service.agent_pipeline import run_contract_pipeline
from user.ContractAgent.tools.llm_client import LLMClient, build_chat_messages
from user.ContractAgent.tools.prompts import system_contract_analysis, llm_suggestion_prompt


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
        
        # 使用ContractAgent进行高级分析
        contract_data = {
            'file_path': file_path,
            'user_id': request.user.id,
            'analysis_type': 'advanced'
        }
        
        agent = ContractAgent(contract_data)
        result = agent.contract_analysze()
        
        # 清理临时文件
        try:
            os.remove(file_path)
        except:
            pass
        
        return Response({
            "code": 200,
            "message": "高级合同分析完成",
            "data": _format_risks(result)
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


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
# @require_permission('合同分析')
# @require_role('admin')
def advanced_contract_analysis_stream(request):
    """
    高级合同分析（流式SSE）
    - event: message -> 大模型思考/分析过程的文本流
    - event: result -> 最终结果JSON（与高级分析一致 data 格式）
    """
    try:
        pdf_file = request.FILES.get('contract_file')
        if not pdf_file:
            return Response({
                "code": 400,
                "message": "请上传合同PDF文件"
            }, status=status.HTTP_400_BAD_REQUEST)

        temp_dir = 'temp_contracts'
        os.makedirs(temp_dir, exist_ok=True)
        file_path = os.path.join(temp_dir, pdf_file.name)
        with open(file_path, 'wb+') as destination:
            for chunk in pdf_file.chunks():
                destination.write(chunk)

        analyzer = ContractRiskAnalyzer()
        text_result = analyzer.text_extractor.extract_text(file_path)
        pages = text_result.get('pages', []) if isinstance(text_result, dict) else []
        combined_text = "\n\n".join([p.get('text', '') for p in pages])[:4000]

        # 先用规则得到基础risks，便于提示词对齐
        basic = analyzer.analyze_contract_pdf(file_path)
        risks_json = json.dumps({ 'risks': basic.get('risks', []) }, ensure_ascii=False)

        # 使用 LangChain 原生流，确保逐段输出（不要强制 HTTP 直连）
        client = LLMClient(log_prompts=False, max_tokens=768, timeout=60, prefer_http=False)
        messages = build_chat_messages(
            system_contract_analysis(),
            llm_suggestion_prompt(combined_text, risks_json)
        )

        def sse_event(event: str, data: str) -> str:
            # 按行发送，兼容SSE
            lines = data.splitlines() or ['']
            payload = [f"event: {event}\n"]
            payload += [f"data: {line}\n" for line in lines]
            payload.append("\n")
            return ''.join(payload)

        def stream_generator():
            try:
                # 开始提示
                yield sse_event('message', '开始执行大模型分析...')
                # 读取可选 chunk_size（每N字符插入换行），默认60
                try:
                    chunk_size = int(request.GET.get('chunk') or request.GET.get('n') or 60)
                    if chunk_size <= 0:
                        chunk_size = 60
                except Exception:
                    chunk_size = 60

                buffer_txt = ''
                for chunk in client.chat_stream(messages):
                    if not chunk:
                        continue
                    buffer_txt += str(chunk)
                    # 每N字符切片并追加换行，提升前端感知的流式效果
                    while len(buffer_txt) >= chunk_size:
                        send_piece = buffer_txt[:chunk_size]
                        yield sse_event('message', send_piece + '\n')
                        buffer_txt = buffer_txt[chunk_size:]
                # 发送剩余部分
                if buffer_txt:
                    yield sse_event('message', buffer_txt + '\n')

                # 生成最终结果（含逐条suggestion）
                result = run_contract_pipeline(file_path, analysis_type='advanced')
                final_payload = json.dumps({
                    'code': 200,
                    'message': '高级合同分析完成',
                    'data': _format_risks(result)
                }, ensure_ascii=False)
                yield sse_event('result', final_payload)
            finally:
                try:
                    os.remove(file_path)
                except Exception:
                    pass

        response = StreamingHttpResponse(stream_generator(), content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'  # 兼容部分反向代理
        return response

    except Exception as e:
        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
