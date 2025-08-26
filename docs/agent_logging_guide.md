## 新增接口接入“调用历史 + 使用统计”指南

目标：任何新接口（如 `test/agent/`）都能把一次调用写入通用历史表 `api_history`，并在 `agent_usage` 里为对应用户与 `api_code` 计数 +1；若有业务会话（如合同 `session_id`），同时写入 `session_api_history` 关联。

### 一、相关数据表（已就绪）
- `api_history`（直连映射，managed=False）：通用调用日志
- `agent_usage`：用户-智能体统计（use_count、last_used_at）
- `session_api_history`：会话与日志的多对多关联
- 可选：`agent_catalog`：`api_code` 的元信息（名称、类型）

### 二、接口内的最小接入步骤
以 DRF 函数视图为例；APIView/视图集同理。

```python
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from user.ContractAgent.service.agent_service import ContractAgent

@api_view(['POST'])
@permission_classes([AllowAny])
def my_new_endpoint(request):
    api_code = 'my.feature.endpoint'   # 定义唯一 api_code
    user_id = request.GET.get('user_id') or getattr(request.user, 'id', None) or 'anonymous'
    session_id = request.GET.get('session_id') or ''  # 若无会话，可留空
    started_at = timezone.now()

    try:
        # 1) 业务逻辑
        data = {"ok": True}

        # 2) 成功：写历史 + 次数+1
        history_id = ContractAgent.record_api_history(
            request=request,
            api_code=api_code,
            user_id=str(user_id),
            status_code=200,
            response_data=data,
            started_at=started_at,
            finished_at=timezone.now(),
        )
        if history_id:
            ContractAgent.link_history_and_increment_usage(
                session_id=str(session_id),   # 若没有会话，可传空串；仍会 +1 使用统计
                api_history_id=history_id,
                user_id=str(user_id),
                api_code=api_code,
                now_dt=timezone.now(),
            )
        return Response({"code": 200, "message": "ok", "data": data}, status=status.HTTP_200_OK)

    except Exception as e:
        # 3) 失败：同样写历史 + 次数+1（status=500）
        history_id = ContractAgent.record_api_history(
            request=request,
            api_code=api_code,
            user_id=str(user_id),
            status_code=500,
            response_data={'error': str(e)},
            started_at=started_at,
            finished_at=timezone.now(),
        )
        if history_id:
            ContractAgent.link_history_and_increment_usage(
                session_id=str(session_id),
                api_history_id=history_id,
                user_id=str(user_id),
                api_code=api_code,
                now_dt=timezone.now(),
            )
        return Response({"code": 500, "message": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
```

要点：
- `api_code` 是统计的关键维度，请保证全局唯一且稳定（如 `contract.advanced_analysis.stream`、`contract.chat.stream`、`test.agent`）。
- 有业务会话时传入 `session_id`，会在 `session_api_history` 里建立关联；没有会话时也会记录 `api_history` 与 `agent_usage`。
- `api_history.created_at` 为调用完成时间；`request_duration` 自动记录耗时（毫秒）。

### 三、可选：登记智能体目录（展示更友好）
在 `agent_catalog` 中插入/维护一条：

```sql
INSERT INTO agent_catalog(api_code, name, type, description)
VALUES ('my.feature.endpoint', '我的功能', 'utility', '示例说明')
ON DUPLICATE KEY UPDATE name=VALUES(name), type=VALUES(type), description=VALUES(description);
```

### 四、查询示例
- 某用户最常用：`AgentUsage.objects.filter(user_id='4').order_by('-use_count')[:10]`
- 最近使用：`AgentUsage.objects.filter(user_id='4').order_by('-last_used_at')[:10]`
- 某会话内调用明细：`SessionApiHistory.objects.filter(session_id=<uuid>).select_related('api_history')`

### 五、在“高级分析（流式）/继续对话”中的现状
- 已内置上述写历史与统计逻辑：
  - `contract.advanced_analysis.stream`：成功与失败都会落 `api_history` + `agent_usage +1`，并关联 `session_api_history`。
  - 如需对“继续对话（流式）”同样统计，按相同方式在对应控制器内调用即可，建议 `api_code='contract.chat.stream'`。


