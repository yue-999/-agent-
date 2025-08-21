import os
import json
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings

from user.ContractAgent.service.agent_pipeline import run_contract_pipeline


class Command(BaseCommand):
    help = "使用合同分析智能体分析本地PDF文件，并输出结构化风险信息。"

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            dest="file_path",
            required=False,
            help="本地PDF文件路径（可选，不传则默认使用 user/ContractAgent/text6.pdf）",
        )
        parser.add_argument(
            "--advanced",
            dest="advanced",
            action="store_true",
            default=False,
            help="启用高级分析（调用大模型）",
        )
        parser.add_argument(
            "--output",
            dest="output",
            default=None,
            help="可选，将分析结果保存为JSON文件的路径",
        )

    def handle(self, *args, **options):
        # 默认PDF路径（项目根目录下）
        default_rel_path = os.path.join("user", "ContractAgent", "text6.pdf")
        default_abs_path = os.path.join(settings.BASE_DIR, default_rel_path)

        file_path_opt = options.get("file_path")
        file_path = file_path_opt or default_abs_path
        is_advanced = options.get("advanced")
        output_path = options.get("output")

        if not file_path or not os.path.exists(file_path):
            raise CommandError(f"文件不存在: {file_path}")

        analysis_type = "advanced" if is_advanced else "basic"
        self.stdout.write(self.style.NOTICE(
            f"开始分析: {file_path} (analysis_type={analysis_type})"
        ))

        result = run_contract_pipeline(file_path, analysis_type=analysis_type)

        # 仅输出前端需要的字段格式
        output_obj = {
            "risks": result.get("risks", []),
        }

        # 控制台打印
        self.stdout.write(json.dumps(output_obj, ensure_ascii=False, indent=2))

        # 可选保存文件
        if output_path:
            try:
                with open(output_path, "w", encoding="utf-8") as f:
                    json.dump(output_obj, f, ensure_ascii=False, indent=2)
                self.stdout.write(self.style.SUCCESS(f"分析结果已保存: {output_path}"))
            except Exception as e:
                raise CommandError(f"保存结果失败: {e}")

        self.stdout.write(self.style.SUCCESS("分析完成"))


