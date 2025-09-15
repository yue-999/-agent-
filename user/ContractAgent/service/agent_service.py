import os
import json
from typing import Dict, Any

import logging
from user.ContractAgent.service.agent_pipeline import run_contract_pipeline
from user.ContractAgent.models.history_model import ContractAssessmentSession
from user.index.pojo.history import ApiCallHistory
from user.index.pojo.agent import AgentUsage, SessionApiHistory
from user.index.pojo.permissionModels import ApiResource
from django.utils import timezone
from datetime import datetime
import pytz

class ContractAgent:

    def __init__(self, contract_data: Dict[str, Any]):
        self.contract_data = contract_data

    def contract_analysze(self) -> Dict[str, Any]:
        """调用合同风险分析器，返回分析结果"""
        file_path = self.contract_data.get("file_path")
        if not file_path or not os.path.exists(file_path):
            return {
                "success": False,
                "error": "合同文件不存在或路径无效"
            }

        analysis_type = self.contract_data.get("analysis_type") or "basic"
        return run_contract_pipeline(file_path, analysis_type)

    # 创建时间
    @classmethod
    def select_at_time(cls,user_id):
        user_key = str(user_id)
        return list(
            ContractAssessmentSession.objects
            .filter(user_id=user_key)
            .order_by("-created_at")
            .values_list("created_at", flat=True)
        )
    # 修改时间
    @classmethod
    def select_up_time(cls, user_id):
        user_key = str(user_id)
        return list(
            ContractAssessmentSession.objects
            .filter(user_id=user_key)
            .order_by("-updated_at")
            .values_list("updated_at", flat=True)
        )
    # 最终状态的时间
    @classmethod
    def select_cp_time(cls, user_id):
        user_key = str(user_id)
        return list(
            ContractAssessmentSession.objects
            .filter(user_id=user_key)
            .order_by("-completed_at")
            .values_list("completed_at", flat=True)
        )

    # 删除会话（带所有权校验）
    @classmethod
    def delete_session_by_id(cls, session_id: str, request_user_id=None, provided_user_id=None) -> Dict[str, Any]:
        try:
            session = ContractAssessmentSession.objects.get(id=session_id)
        except ContractAssessmentSession.DoesNotExist:
            return {"success": False, "code": 404, "message": "会话不存在"}

        # 所有权校验
        if request_user_id is not None:
            if str(session.user_id) != str(request_user_id):
                return {"success": False, "code": 403, "message": "无权删除此会话"}
        else:
            if not provided_user_id or str(session.user_id) != str(provided_user_id):
                return {"success": False, "code": 403, "message": "无权删除此会话（需要匹配的user_id）"}

        session.delete()
        return {"success": True, "code": 200, "message": "删除成功", "data": {"session_id": str(session_id)}}

    # 记录一次日志与会话的关联，并维护使用统计
    @classmethod
    def link_history_and_increment_usage(
        cls,
        session_id: str,
        api_history_id: int,
        user_id: str,
        api_code: str,
        now_dt=None,
    ) -> None:
        # 链接会话与日志
        try:
            session = ContractAssessmentSession.objects.get(id=session_id)
            history = ApiCallHistory.objects.get(id=api_history_id)
            SessionApiHistory.objects.get_or_create(session=session, api_history=history)
        except Exception as e:
            logging.getLogger(__name__).warning("link Session->History failed: %s", e)

        # 维护使用统计
        try:
            usage, _ = AgentUsage.objects.get_or_create(user_id=str(user_id), api_code=str(api_code))
            usage.use_count = (usage.use_count or 0) + 1
            if now_dt is not None:
                usage.last_used_at = now_dt
            else:
                usage.last_used_at = timezone.now().strftime('%Y-%m-%d-%H-%M')
            usage.save()
        except Exception as e:
            logging.getLogger(__name__).warning("increment usage failed: %s", e)


    # 记录一条通用 API 调用历史，返回其ID
    @classmethod
    def record_api_history(
        cls,
        request,
        api_code: str,
        user_id: str,
        status_code: int,
        response_data: Any = None,
        started_at=None,
        finished_at=None,
    ) -> int:
        try:
            # 若存在外键：api_history.api_code -> api_resources.code，确保资源行存在
            try:
                if api_code:
                    ApiResource.objects.get_or_create(
                        code=str(api_code),
                        defaults={
                            'name': str(api_code),
                            'api_path': '/',
                            'http_method': 'POST',
                            'description': 'autocreated for logging',
                            'category': 'logging',
                            'status': 1,
                            'is_public': 1,
                        }
                    )
            except Exception:
                pass

            tz = pytz.timezone('Asia/Shanghai')
            # 确保 started_at/finished_at 是 datetime 对象
            if isinstance(started_at, str):
                try:
                    started_at = datetime.strptime(started_at, '%Y-%m-%d-%H-%M').replace(tzinfo=tz)
                except:
                    started_at = datetime.now(tz)
            else:
                started_at = started_at or datetime.now(tz)

            if isinstance(finished_at, str):
                try:
                    finished_at = datetime.strptime(finished_at, '%Y-%m-%d-%H-%M').replace(tzinfo=tz)
                except:
                    finished_at = datetime.now(tz)
            else:
                finished_at = finished_at or datetime.now(tz)

            duration_ms = int((finished_at - started_at).total_seconds() * 1000)

            try:
                client_ip = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR')
            except Exception:
                client_ip = None
            try:
                user_agent = request.META.get('HTTP_USER_AGENT')
            except Exception:
                user_agent = None

            try:
                req_params = {}
                if hasattr(request, 'GET'):
                    req_params['GET'] = dict(request.GET)
                if hasattr(request, 'POST'):
                    # 仅记录键，避免大文件
                    req_params['POST'] = {k: '[file]' if k in (request.FILES or {}) else request.POST.get(k) for k in (request.POST or {}).keys()}
                if hasattr(request, 'FILES') and request.FILES:
                    req_params['FILES'] = {k: getattr(f, 'name', 'file') for k, f in request.FILES.items()}
            except Exception:
                req_params = None

            logger = logging.getLogger(__name__)
            logger.info("record_api_history begin: code=%s status=%s", api_code, status_code)
            history = ApiCallHistory.objects.create(
                api_code=str(api_code),
                request_params=json.dumps(req_params, ensure_ascii=False) if req_params is not None else None,
                response_data=(json.dumps(response_data, ensure_ascii=False) if isinstance(response_data, (dict, list)) else (str(response_data) if response_data is not None else None)),
                response_status=int(status_code) if status_code is not None else None,
                client_ip=client_ip,
                user_agent=user_agent,
                request_duration=duration_ms,
                invoker_user_id=int(user_id) if str(user_id).isdigit() else None,
                created_at=finished_at.strftime('%Y-%m-%d-%H-%M'),
            )
            logger.info("record_api_history ok: id=%s", getattr(history, 'id', None))
            return int(history.id)
        except Exception as e:
            logging.getLogger(__name__).error("record_api_history failed: %s", e)
            return 0

