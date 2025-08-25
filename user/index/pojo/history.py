from django.db import models


class ApiCallHistory(models.Model):
    """API 调用历史（与现有表结构对应）。

    字段来源于现有数据库表：
    - id: bigint 主键
    - api_code: varchar(50)
    - request_params: text
    - response_data: text
    - response_status: int
    - client_ip: varchar(45)
    - user_agent: varchar(512)
    - request_duration: int （耗时，毫秒或秒，按实际写入）
    - invoker_user_id: bigint （调用用户ID，如存在）
    - created_at: timestamp（创建时间）
    """

    id = models.BigAutoField(primary_key=True)
    api_code = models.CharField(max_length=50)
    request_params = models.TextField(null=True, blank=True)
    response_data = models.TextField(null=True, blank=True)
    response_status = models.IntegerField(null=True, blank=True)
    client_ip = models.CharField(max_length=45, null=True, blank=True)
    user_agent = models.CharField(max_length=512, null=True, blank=True)
    request_duration = models.IntegerField(null=True, blank=True)
    invoker_user_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'api_history'
        managed = False  # 直接映射已存在表，Django 不管理迁移
        indexes = [
            models.Index(fields=['api_code']),
            models.Index(fields=['created_at']),
        ]
        verbose_name = 'API 调用历史'
        verbose_name_plural = 'API 调用历史'

    def __str__(self) -> str:
        return f"{self.api_code} - {self.response_status}"


