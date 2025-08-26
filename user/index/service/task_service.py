from django.db import transaction
from django.utils import timezone

from user.index.pojo.task_model import Task



class TaskService:
    def __init__(self):
        pass

    # 添加待办事项
    def add_task(self, task_data):
        with transaction.atomic():
            task = Task.objects.create(
                title=task_data.get('title'),
                due_date=task_data.get('due_date'),
                user_id=task_data.get('user'),
            )
            return task

    @staticmethod
    def mark_expired_tasks():
        today = timezone.now().date()
        expired_tasks = Task.objects.filter(
            due_date__lt=today,
            status__in=[Task.STATUS_PENDING]  # 只处理待处理状态的任务
        )

        with transaction.atomic():
            for task in expired_tasks:
                task.status = Task.STATUS_EXPIRED
                task.save()

        return expired_tasks.count()

    @staticmethod
    def complete_task(task_id):
        with transaction.atomic():
            try:
                task = Task.objects.select_for_update().get(id=task_id)

                if task.is_expired():
                    return "任务已过期，无法完成"

                task.status = Task.STATUS_COMPLETED
                task.save()
                return "任务已标记为完成"

            except Task.DoesNotExist:
                return "任务不存在"

    @staticmethod
    def delete_tasks(task_ids):
        """
        删除指定任务（支持单个或多个任务）
        :param task_ids: 任务ID列表
        :return: (success, message, deleted_count)
        """
        # 确保 task_ids 是列表形式
        if not isinstance(task_ids, list):
            task_ids = [task_ids]

        valid_ids = []
        invalid_ids = []

        # 验证所有任务ID
        for task_id in task_ids:
            try:
                # 确保 task_id 是整数
                valid_ids.append(int(task_id))
            except (TypeError, ValueError):
                invalid_ids.append(str(task_id))

        # 如果有无效的任务ID
        if invalid_ids:
            return False, f"无效的任务ID: {', '.join(invalid_ids)}", 0

        # 如果没有有效的任务ID
        if not valid_ids:
            return False, "没有有效的任务ID", 0

        try:
            with transaction.atomic():
                # 获取所有存在的任务
                tasks = Task.objects.filter(id__in=valid_ids)
                existing_ids = tasks.values_list('id', flat=True)
                deleted_count = len(existing_ids)

                # 检查是否有任务不存在
                missing_ids = set(valid_ids) - set(existing_ids)

                # 删除所有存在的任务
                tasks.delete()

                # 如果有部分任务不存在
                if missing_ids:
                    missing_str = ', '.join(map(str, missing_ids))
                    return True, f"成功删除 {deleted_count} 个任务，但以下任务不存在: {missing_str}", deleted_count

                return True, f"成功删除 {deleted_count} 个任务", deleted_count

        except Exception as e:
            return False, f"删除任务时出错: {str(e)}", 0


