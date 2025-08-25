import os
import json
from typing import Dict, Any

from user.ContractAgent.service.agent_pipeline import run_contract_pipeline
from user.ContractAgent.models.history_model import ContractAssessmentSession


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

