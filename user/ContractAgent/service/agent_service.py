import os
import json
from typing import Dict, Any

from user.ContractAgent.service.agent_pipeline import run_contract_pipeline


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
