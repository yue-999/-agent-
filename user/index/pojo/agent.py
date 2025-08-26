from django.db import models

from user.ContractAgent.models.history_model import ContractAssessmentSession
from user.index.pojo.history import ApiCallHistory


class AgentCatalog(models.Model):
    """智能体目录，用于规范 api_code 与展示信息。"""

    api_code = models.CharField(max_length=50, primary_key=True)
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=50, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'agent_catalog'
        indexes = [
            models.Index(fields=['type']),
        ]

    def __str__(self) -> str:
        return f"{self.api_code} - {self.name}"


class SessionApiHistory(models.Model):
    """会话与通用API日志的多对多关联（一次会话会产生多条日志）。"""

    id = models.BigAutoField(primary_key=True)
    session = models.ForeignKey(ContractAssessmentSession, on_delete=models.CASCADE, db_column='session_id')
    api_history = models.ForeignKey(
        ApiCallHistory,
        on_delete=models.CASCADE,
        db_column='api_history_id',
        db_constraint=False  # 直接映射外键，不在DB层创建约束，避免类型不兼容
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'session_api_history'
        unique_together = (('session', 'api_history'),)
        indexes = [
            models.Index(fields=['session']),
            models.Index(fields=['api_history']),
        ]


class AgentUsage(models.Model):
    """用户-智能体 使用统计（用于快速榜单/最近使用）。"""

    id = models.BigAutoField(primary_key=True)
    user_id = models.CharField(max_length=255)
    api_code = models.CharField(max_length=50)
    use_count = models.IntegerField(default=0)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'agent_usage'
        unique_together = (('user_id', 'api_code'),)
        indexes = [
            models.Index(fields=['user_id']),
            models.Index(fields=['api_code']),
            models.Index(fields=['last_used_at']),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} - {self.api_code}: {self.use_count}"


