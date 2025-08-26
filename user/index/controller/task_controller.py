
from rest_framework import status
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from user.index.pojo.task_model import Task
from user.index.service.task_service import TaskService




task_service = TaskService()

@api_view(['POST'])
@permission_classes([AllowAny])
def task_list(request):

    t_list = task_service.add_task(request.data)
    task_data = {

        'title': t_list.title,
        'due_date': t_list.due_date,
        'user_id': t_list.user_id,

    }
    return Response({"code":200,"data":task_data},status=status.HTTP_200_OK)

@api_view(['GET'])
def complete_task(request):
    task_id = request.query_params.get('task_id')
    result = TaskService.complete_task(task_id)
    return Response({"message": result})


@api_view(['GET'])
@permission_classes([AllowAny])
def mark_expired_tasks(request):
    """手动触发标记所有过期任务"""
    TaskService.mark_expired_tasks()
    return Response({
        "code": 200,
        "message": f"成功标记过期任务"
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([AllowAny])
def delete_tasks(request):
    # 获取查询参数中的 task_id
    task_ids = request.query_params.getlist('task_id')

    # 如果没有提供任何 task_id
    if not task_ids:
        return Response(
            {"code": 400, "error": "至少需要一个 task_id 参数"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # 调用服务层删除任务
    success, message, count = TaskService.delete_tasks(task_ids)

    # 根据操作结果返回响应
    if success:
        return Response({
            "code": 200,
            "message": message,
            "deleted_count": count
        }, status=status.HTTP_200_OK)
    else:
        return Response({
            "code": 400,
            "error": message,
            "deleted_count": count
        }, status=status.HTTP_400_BAD_REQUEST)