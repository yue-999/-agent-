from django.db import models, transaction
from django.conf import settings
from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.utils import timezone


class Task(models.Model):
    # 状态选择项
    STATUS_PENDING = 0
    STATUS_COMPLETED = 1
    STATUS_EXPIRED = 2
    STATUS_CHOICES = (
        (STATUS_PENDING, 'pending'),
        (STATUS_COMPLETED, 'completed'),
        (STATUS_COMPLETED, 'expired'),
    )

    # 字段定义
    id = models.AutoField(primary_key=True)  # 主键
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,  # 关联到用户模型
        on_delete=models.RESTRICT,  # 删除时限制
        db_column='user_id',  # 数据库列名
        db_index=True,  # 创建索引
        related_name='task'  # 反向关系名称
    )
    title = models.CharField(max_length=100, null=False)  # 标题，不允许为空
    status = models.SmallIntegerField(
        choices=STATUS_CHOICES,
        default=STATUS_PENDING
    )  # 状态，使用SmallIntegerField近似代替tinyint
    due_date = models.DateField(null=True, blank=True)  # 截止日期，允许为空
    created_at = models.DateTimeField(auto_now_add=True)  # 创建时间，自动设置
    updated_at = models.DateTimeField(auto_now=True)  # 更新时间，自动设置

    class Meta:
        db_table = 'tasks'  # 数据库表名
        indexes = [
            models.Index(fields=['user'], name='user_id'),  # 索引配置
        ]

    def __str__(self):
        return f"{self.title} (User: {self.user_id})"

    def is_expired(self):
        """检查任务是否已过期"""
        if self.due_date and timezone.now().date() > self.due_date:
            return True
        return False



# 信号处理器 - 在保存前自动检查任务是否过期
@receiver(pre_save, sender=Task)
def check_task_expiration(sender, instance, **kwargs):
    """
    在保存任务前自动检查是否过期
    如果任务已过期且尚未标记为过期状态，则自动标记为过期
    """
    if instance.due_date and instance.due_date < timezone.now().date():
        if instance.status != Task.STATUS_EXPIRED:
            instance.status = Task.STATUS_EXPIRED