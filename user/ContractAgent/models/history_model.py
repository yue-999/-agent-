from django.db import models
import uuid
from django.utils import timezone

from django.utils import timezone

class ContractAssessmentSession(models.Model):
    # 状态选择定义
    class Status(models.TextChoices):
        PROCESSING = 'processing', '处理中'
        COMPLETED = 'completed', '已完成'
        FAILED = 'failed', '已失败'

    # 主键使用UUID
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # 用户标识符
    user_id = models.CharField(max_length=255)

    # 会话标题/摘要
    session_title = models.CharField(max_length=255, null=True, blank=True)

    # 原始文件名
    original_file_name = models.CharField(max_length=255, null=True, blank=True)

    # 文件哈希值
    file_hash = models.CharField(max_length=64, null=True, blank=True)

    # 会话数据 (JSON字段) - 重新设计结构
    session_data = models.JSONField(default=dict)  # 添加默认值

    # 会话状态
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PROCESSING
    )

    # 创建时间 (自动设置)
    created_at = models.DateTimeField(auto_now_add=True)

    # 更新时间 (自动更新)
    updated_at = models.DateTimeField(auto_now=True)

    # 完成时间 (可空)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'contract_assessment_sessions'
        indexes = [
            models.Index(fields=['user_id']),
            models.Index(fields=['status']),
            models.Index(fields=['created_at']),
            models.Index(fields=['file_hash']),
        ]
        ordering = ['-created_at']

    def __str__(self):
        return f"Session {self.id} - {self.user_id} - {self.status}"

    def mark_completed(self):
        """标记会话为已完成状态"""
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now().strftime('%Y-%m-%d-%H-%M')
        self.save()

    def mark_failed(self):
        """标记会话为失败状态"""
        self.status = self.Status.FAILED
        self.completed_at = timezone.now().strftime('%Y-%m-%d-%H-%M')
        self.save()

    def add_message(self, role, content, analysis=None, context=None):
        """添加对话消息到会话数据"""
        if 'messages' not in self.session_data:
            self.session_data['messages'] = []

        message = {
            'id': str(uuid.uuid4()),
            'role': role,
            'content': content,
            'timestamp': timezone.now().strftime('%Y-%m-%d-%H-%M')
        }

        if analysis:
            message['analysis'] = analysis

        if context:
            message['context'] = context

        self.session_data['messages'].append(message)
        self.save()
        return message

    def add_analysis_result(self, result):
        """添加分析结果到会话数据"""
        self.session_data['analysis_result'] = result
        self.save()