import hashlib
import time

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

# 导入权限装饰器
from user.index.decorators.permission_decorators import require_permission, require_role

# 导入ContractAgent服务
from user.ContractAgent.service.agent_service import ContractAgent
from user.ContractAgent.tools.pdf_ocr_tool import ContractRiskAnalyzer
from user.ContractAgent.service.agent_pipeline import run_contract_pipeline
from user.ContractAgent.tools.llm_client import LLMClient, build_chat_messages
from user.ContractAgent.tools.prompts import system_contract_analysis, llm_suggestion_prompt, llm_suggestion_for_one_risk_prompt
from user.ContractAgent.models.history_model import ContractAssessmentSession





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
        session_id = request.POST.get('session_id') or request.data.get('session_id')
        user_msg = request.POST.get('message') or request.data.get('message') or ''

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

                if user_msg:
                    session_instance.add_message('user', user_msg)

                # 准备上下文
                sdata = session_instance.session_data or {}
                risks = (((sdata.get('analysis_result') or {}).get('data') or {}).get('risks') or [])
                # 取前若干条风险概述用于上下文
                risk_summaries = []
                for r in risks[:8]:
                    desc = (r.get('desc') or '')[:120]
                    page = r.get('page')
                    risk_summaries.append(f"- P{page}: {desc}")
                risks_context = "\n".join(risk_summaries)

                context_note = (
                    "以下为与本合同相关的风险提要，供回答时参考：\n" + risks_context
                ) if risk_summaries else ""

                chat_user_prompt = (context_note + "\n\n用户问题：" + user_msg).strip()

                client = LLMClient(log_prompts=False, max_tokens=768, timeout=120, prefer_http=True)
                messages = build_chat_messages(system_contract_analysis(), chat_user_prompt, history=sdata.get('messages'))

                full_content = ""
                for chunk in client.chat_stream(messages):
                    if not chunk:
                        continue
                    full_content += str(chunk)
                    yield sse_event('chat', str(chunk))

                if full_content:
                    session_instance.add_message('ai', full_content)

                final_payload = json.dumps({
                    'code': 200,
                    'message': '对话完成',
                    'data': {
                        'content': full_content,
                        'session_id': str(session_instance.id)
                    }
                }, ensure_ascii=False)
                yield sse_event('result', final_payload)
            except Exception as e:
                err = json.dumps({'code': 500, 'message': f'对话出错: {str(e)}'}, ensure_ascii=False)
                yield sse_event('result', err)

        response = StreamingHttpResponse(stream_generator(), content_type='text/event-stream; charset=utf-8')
        response['Cache-Control'] = 'no-cache, no-transform'
        response['X-Accel-Buffering'] = 'no'
        response['Connection'] = 'keep-alive'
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
            basic_result = analyzer.analyze_contract_pdf(file_path)
            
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
    高级合同分析（流式SSE）
    - event: message -> 大模型思考/分析过程的文本流
    - event: result -> 最终结果JSON（与高级分析一致 data 格式）
    """
    file_path = None
    session_instance = None
    user_id = request.POST.get('user_id', 'anonymous')
    started_at = timezone.now()
    try:
        pdf_file = request.FILES.get('contract_file')

        if not pdf_file:
            return Response({
                "code": 400,
                "message": "请上传合同PDF文件"
            }, status=status.HTTP_400_BAD_REQUEST)


        # 创建会话记录
        session_instance = ContractAssessmentSession(
            user_id=user_id,
            original_file_name=pdf_file.name,
            status=ContractAssessmentSession.Status.PROCESSING,
            session_data={},

        )
        session_instance.save()

        # 记录用户上传文件的操作
        session_instance.add_message(
            role='user',
            content=f'上传合同文件: {pdf_file.name}',
            context={'action': 'file_upload'}
        )

        temp_dir = 'temp_contracts'
        os.makedirs(temp_dir, exist_ok=True)
        file_path = os.path.join(temp_dir, pdf_file.name)
        with open(file_path, 'wb+') as destination:
            for chunk in pdf_file.chunks():
                destination.write(chunk)

        def sse_event(event: str, data: str) -> str:
            # 按行发送，兼容SSE
            lines = data.splitlines() or ['']
            payload = [f"event: {event}\n"]
            payload += [f"data: {line}\n" for line in lines]
            payload.append("\n")
            return ''.join(payload)

        def stream_generator():
            nonlocal file_path
            success = False
            risk_count_for_log = 0
            error_str_for_log = None
            try:
                # 开始提示
                start_msg = '开始执行合同分析...'
                yield sse_event('message', start_msg)
                session_instance.add_message('ai', start_msg)

                # 第一步：文本提取
                extract_msg = '正在提取PDF文本内容...'
                yield sse_event('message', extract_msg)
                session_instance.add_message('ai', extract_msg)

                analyzer = ContractRiskAnalyzer()
                text_result = analyzer.text_extractor.extract_text(file_path)
                pages = text_result.get('pages', []) if isinstance(text_result, dict) else []
                combined_text = "\n\n".join([p.get('text', '') for p in pages])[:4000]

                extract_complete_msg = f'文本提取完成，共{len(pages)}页，总长度{len(combined_text)}字符'
                yield sse_event('message', extract_complete_msg)
                session_instance.add_message('ai', extract_complete_msg)

                # 第二步：规则基础分析
                basic_analysis_msg = '正在进行规则基础风险分析...'
                yield sse_event('message', basic_analysis_msg)
                session_instance.add_message('ai', basic_analysis_msg)

                basic = analyzer.analyze_contract_pdf(file_path)
                basic_risks = basic.get('risks', [])

                basic_complete_msg = f'规则分析完成，发现{len(basic_risks)}个风险点'
                yield sse_event('message', basic_complete_msg)
                session_instance.add_message('ai', basic_complete_msg)

                # 第三步：调用 LangGraph 高级流水线
                advanced_msg = '正在进行LangGraph高级智能分析...'
                yield sse_event('message', advanced_msg)
                session_instance.add_message('ai', advanced_msg)

                try:
                    # 先流式输出：风险识别阶段的思考过程
                    try:
                        think_msg = '开始风险识别思考流...'
                        yield sse_event('message', think_msg)
                        session_instance.add_message('ai', think_msg)

                        think_client = LLMClient(log_prompts=False, max_tokens=1024, timeout=90, prefer_http=True)
                        think_user = (
                                '请先用【思考】分步骤说明如何从合同文本中识别风险（关键特征、定位方法、判定标准等），'
                                '随后会输出JSON，但本阶段仅需输出思考文本。\n\n合同文本（节选）：\n' + combined_text[:2000]
                        )

                        # 记录用户的思考请求
                        session_instance.add_message('user', '请求风险识别思考')

                        think_messages = build_chat_messages(system_contract_analysis(), think_user)
                        think_content = ""
                        for tchunk in think_client.chat_stream(think_messages):
                            print("chunk:", repr(tchunk))
                            if not tchunk:
                                continue
                            think_content += str(tchunk)
                            yield sse_event('risk_think', str(tchunk))

                        # 记录AI的思考回复
                        session_instance.add_message('ai', think_content, analysis={'type': 'risk_thinking'})

                        think_end_msg = '风险识别思考流结束'
                        yield sse_event('message', think_end_msg)
                        session_instance.add_message('ai', think_end_msg)
                    except Exception as te:
                        error_msg = f'[提示] 风险识别思考流异常: {str(te)}，已跳过'
                        yield sse_event('message', error_msg)
                        session_instance.add_message('ai', error_msg, analysis={'error': str(te)})

                    # 始终开启逐条建议生成
                    suggest_msg = '将为每条风险生成建议（已默认开启）...'
                    yield sse_event('message', suggest_msg)
                    session_instance.add_message('ai', suggest_msg)

                    # 先不生成建议，尽快得到risks返回
                    advanced_result = run_contract_pipeline(
                        file_path,
                        analysis_type='advanced',
                        skip_suggestions=True,
                        disable_merge=(str(request.GET.get('merge') or '').lower() in ('off', '0', 'false', 'no'))
                    )

                    # 记录高级分析结果
                    try:
                        risk_count_msg = f"LangGraph高级结果风险数量: {len((advanced_result or {}).get('risks', []))}"
                        yield sse_event('message', risk_count_msg)
                        session_instance.add_message('ai', risk_count_msg)
                    except Exception:
                        pass

                    formatted = _format_risks(advanced_result)
                    # 若高级流水线产出为空，则回退到基础分析结果，保证有risks
                    if not formatted.get('risks'):
                        fallback_msg = '[提示] 高级流水线返回为空，使用规则分析结果作为兜底'
                        yield sse_event('message', fallback_msg)
                        session_instance.add_message('ai', fallback_msg)
                        formatted = _format_risks(basic)
                except Exception as e:
                    warning_msg = f'[警告] 高级流水线异常: {str(e)}，回退到规则分析结果'
                    yield sse_event('message', warning_msg)
                    session_instance.add_message('ai', warning_msg, analysis={'error': str(e)})
                    formatted = _format_risks(basic)

                # 调试：报告最终返回风险数量
                try:
                    final_risk_msg = f"最终返回风险数量: {len(formatted.get('risks', []))}"
                    yield sse_event('message', final_risk_msg)
                    session_instance.add_message('ai', final_risk_msg)
                except Exception:
                    pass

                final_payload = json.dumps({
                    'code': 200,
                    'message': '高级合同分析完成',
                    'data': formatted,
                    'session_id': str(session_instance.id)
                }, ensure_ascii=False)

                completion_msg = '分析完成，准备输出结果...'
                yield sse_event('message', completion_msg)
                session_instance.add_message('ai', completion_msg)

                # 为避免部分客户端在收到 result 后主动结束连接：
                # 这里改为预览事件 preview，最终 result 将在建议生成完成后统一发送
                if len(final_payload) > 8000:
                    large_msg = '分析结果较大，正在分批发送预览...'
                    yield sse_event('message', large_msg)
                    session_instance.add_message('ai', large_msg)

                    chunk_size = 4000
                    for i in range(0, len(final_payload), chunk_size):
                        chunk = final_payload[i:i + chunk_size]
                        if i == 0:
                            yield sse_event('preview', chunk)
                        else:
                            yield sse_event('preview_continue', chunk)
                else:
                    yield sse_event('preview', final_payload)

                # 逐条流式推送建议，并在最后推送带建议的最终结果
                if True:
                    try:
                        suggest_start_msg = '开始逐条生成建议...'
                        yield sse_event('message', suggest_start_msg)
                        session_instance.add_message('ai', suggest_start_msg)

                        client = LLMClient(log_prompts=False, max_tokens=768, timeout=120, prefer_http=True)
                        risks_list = list(formatted.get('risks', []))
                        suggestion_sent_idx = set()

                        for idx, item in enumerate(risks_list):
                            risk_desc = item.get('desc') or ''
                            risk_text = item.get('text') or ''

                            # 记录用户的风险描述（作为对话上下文）
                            session_instance.add_message(
                                'user',
                                f"请为风险 '{risk_desc[:50]}{'...' if len(risk_desc) > 50 else ''}' 生成改进建议",
                                context={'risk_index': idx, 'risk_desc': risk_desc}
                            )

                            messages = build_chat_messages(
                                system_contract_analysis(),
                                llm_suggestion_for_one_risk_prompt(risk_desc, risk_text, combined_text)
                            )
                            suggestion = ''
                            # 重试最多2次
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
                                suggestion = (
                                    f"修改方向：依据风险'{(risk_desc or '')[:20]}'补充量化标准/权责/期限。\n"
                                    f"示例条款：围绕‘{(risk_text or '相关条款')[:12]}’明确参数、流程与责任分担。\n"
                                    f"控制点：设置验收与违约联动、复核/通知流程。"
                                )

                            item['suggestion'] = suggestion
                            incremental = json.dumps({'index': idx, 'suggestion': suggestion}, ensure_ascii=False)
                            yield sse_event('suggestion', incremental)

                            # 记录AI的建议回复
                            session_instance.add_message(
                                'ai',
                                suggestion,
                                analysis={
                                    'type': 'risk_suggestion',
                                    'risk_index': idx,
                                    'risk_desc': risk_desc
                                }
                            )

                            try:
                                suggestion_sent_idx.add(idx)
                            except Exception:
                                pass

                        # 推送带建议的最终结果（确保每条都有建议）
                        for i, it in enumerate(risks_list):
                            if not it.get('suggestion'):
                                it['suggestion'] = '修改方向：细化权责与量化指标；示例条款：明确参数/流程；控制点：设验收与违约联动。'
                            # 如该index未推送过suggestion事件，则补发一次，保证前端计数一致
                            if i not in suggestion_sent_idx:
                                try:
                                    incremental = json.dumps({'index': i, 'suggestion': it['suggestion']},
                                                             ensure_ascii=False)
                                    yield sse_event('suggestion', incremental)

                                    # 记录补发的建议
                                    session_instance.add_message(
                                        'ai',
                                        it['suggestion'],
                                        analysis={
                                            'type': 'risk_suggestion',
                                            'risk_index': i,
                                            'risk_desc': it.get('desc', '')
                                        }
                                    )

                                    suggestion_sent_idx.add(i)
                                except Exception:
                                    pass

                        if session_instance:
                            session_data = {
                                "analysis_info": {
                                    "file_name": pdf_file.name,
                                    "analysis_type": "advanced",
                                    "analysis_time": timezone.localtime().isoformat(),
                                    "total_pages": len(pages),
                                    "text_length": len(combined_text),
                                    "total_risks": len(risks_list)
                                },
                                "analysis_result": {
                                    "code": 200,
                                    "message": "高级合同分析完成",
                                    "data": {
                                        "risks": risks_list  # 这是包含所有风险和建议的完整列表
                                    }
                                },
                                "processing_steps": [
                                    {
                                        "step": "text_extraction",
                                        "status": "completed",
                                        "pages_extracted": len(pages)
                                    },
                                    {
                                        "step": "basic_analysis",
                                        "status": "completed",
                                        "risks_found": len(basic_risks)
                                    },
                                    {
                                        "step": "advanced_analysis",
                                        "status": "completed"
                                    },
                                    {
                                        "step": "suggestion_generation",
                                        "status": "completed",
                                        "suggestions_generated": len(risks_list)
                                    }
                                ]
                            }

                            session_instance.session_data = session_data
                            session_instance.session_title = f"{pdf_file.name} - 高级分析报告"
                            session_instance.status = ContractAssessmentSession.Status.COMPLETED
                            session_instance.completed_at = timezone.localtime()
                            session_instance.save()

                        final_with_sugg = json.dumps({
                            'code': 200,
                            'message': '高级合同分析完成',
                            'data': {'risks': risks_list},
                            'session_id': str(session_instance.id)
                        }, ensure_ascii=False)

                        yield sse_event('result', final_with_sugg)
                        yield sse_event('result_end', 'true')

                        # 记录最终结果
                        session_instance.add_message(
                            'ai',
                            '分析已完成，生成最终报告',
                            analysis={'type': 'final_result', 'risk_count': len(risks_list)}
                        )
                        success = True
                        risk_count_for_log = len(risks_list)
                    except Exception as e:
                        error_msg = f'[警告] 生成建议时出现问题: {str(e)}'
                        yield sse_event('message', error_msg)
                        session_instance.add_message('ai', error_msg, analysis={'error': str(e)})

            except Exception as e:
                # 发送错误信息
                error_payload = json.dumps({
                    'code': 500,
                    'message': f'分析过程中出现错误: {str(e)}',
                    'data': {'risks': []}
                }, ensure_ascii=False)
                yield sse_event('result', error_payload)

                # 记录错误信息
                if session_instance:
                    session_instance.add_message('ai', f'分析失败: {str(e)}', analysis={'error': str(e)})
                    session_instance.status = ContractAssessmentSession.Status.FAILED
                    session_instance.session_data = {
                        "error": str(e),
                        "timestamp": timezone.localtime().isoformat()
                    }
                    session_instance.save()
                error_str_for_log = str(e)
            finally:
                # 清理临时文件
                if file_path and os.path.exists(file_path):
                    try:
                        os.remove(file_path)
                    except Exception:
                        pass
                # 无论成功失败都写一条通用日志，并累加使用次数
                try:
                    status_code = 200 if success else 500
                    response_data = {'risk_count': risk_count_for_log} if success else {'error': error_str_for_log or 'unknown'}
                    history_id = ContractAgent.record_api_history(
                        request=request,
                        api_code='contract.advanced_analysis.stream',
                        user_id=str(user_id),
                        status_code=status_code,
                        response_data=response_data,
                        started_at=started_at,
                        finished_at=timezone.now(),
                    )
                    if history_id and session_instance:
                        ContractAgent.link_history_and_increment_usage(
                            session_id=str(session_instance.id),
                            api_history_id=history_id,
                            user_id=str(user_id),
                            api_code='contract.advanced_analysis.stream',
                            now_dt=timezone.now(),
                        )
                except Exception:
                    pass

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
                "timestamp": timezone.localtime().isoformat()
            }
            session_instance.save()

        return Response({
            "code": 500,
            "message": f"服务器错误: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


