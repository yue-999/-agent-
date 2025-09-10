import re
from typing import TypedDict, Literal

import pymysql
from dotenv import load_dotenv
from langchain.chains.sql_database.query import create_sql_query_chain
from langchain_community.utilities import SQLDatabase
from langchain_tavily import TavilySearch
from langgraph.constants import END
from langgraph.graph import StateGraph
from rest_framework import generics
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from user.index.pojo.userModels import CustomUser
from .models import PurchaseOrder, PurchaseReturnOrder, Supplier, Product, PurchaseApproval, PurchaseReturnApproval
from .serializers import (
    PurchaseOrderListSerializer, PurchaseReturnOrderListSerializer,
    PurchaseOrderDetailSerializer, PurchaseReturnOrderDetailSerializer,
    SupplierSerializer, ProductSerializer, PurchaseOrderForReturnSerializer,
    PurchaseOrderCreateSerializer, PurchaseReturnOrderCreateSerializer, PurchaseApprovalSerializer,
    PurchaseReturnApprovalSerializer
)

load_dotenv()


class PurchaseOrderListView(generics.ListAPIView):
    """采购订单列表视图"""
    queryset = PurchaseOrder.objects.all()
    serializer_class = PurchaseOrderListSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """可选：添加过滤和排序功能"""
        queryset = super().get_queryset()
        # 可以根据需要添加状态过滤
        status = self.request.query_params.get('status')
        if status:
            queryset = queryset.filter(status=status)
        return queryset.order_by('-create_time')


class PurchaseReturnOrderListView(generics.ListAPIView):
    """采购退单列表视图"""
    queryset = PurchaseReturnOrder.objects.all()
    serializer_class = PurchaseReturnOrderListSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """可选：添加过滤和排序功能"""
        queryset = super().get_queryset()
        # 可以根据需要添加状态过滤
        status = self.request.query_params.get('status')
        if status:
            queryset = queryset.filter(status=status)
        return queryset.order_by('-create_time')


class PurchaseOrderDetailView(generics.RetrieveAPIView):
    """采购订单详情视图"""
    queryset = PurchaseOrder.objects.all()
    serializer_class = PurchaseOrderDetailSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = 'order_number'


class PurchaseReturnOrderDetailView(generics.RetrieveAPIView):
    """采购退单详情视图"""
    queryset = PurchaseReturnOrder.objects.all()
    serializer_class = PurchaseReturnOrderDetailSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = 'return_order_number'


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def supplier_list(request):
    """查询所有供应商信息"""
    suppliers = Supplier.objects.all()
    serializer = SupplierSerializer(suppliers, many=True)
    return Response(serializer.data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def product_list(request):
    """查询所有商品信息"""
    products = Product.objects.all()
    serializer = ProductSerializer(products, many=True)
    return Response(serializer.data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def purchase_order_for_return_list(request):
    """查询所有可用于退货的采购订单"""
    # 这里可以根据业务需求筛选可退货的订单，例如只显示已完成的订单
    purchase_orders = PurchaseOrder.objects.filter(status='completed')
    serializer = PurchaseOrderForReturnSerializer(purchase_orders, many=True)
    return Response(serializer.data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def purchase_order_detail_for_return(request, order_number):
    """根据采购订单号获取详细信息（用于退货）"""
    try:
        purchase_order = PurchaseOrder.objects.get(order_number=order_number)
        serializer = PurchaseOrderForReturnSerializer(purchase_order)
        return Response(serializer.data)
    except PurchaseOrder.DoesNotExist:
        return Response({'error': '采购订单不存在'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_purchase_order(request):
    """创建采购订单"""
    serializer = PurchaseOrderCreateSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_purchase_return_order(request):
    """创建采购退单"""
    serializer = PurchaseReturnOrderCreateSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_purchase_order(request, order_number):
    """审批采购订单"""
    try:
        # 检查用户权限
        from user.index.decorators.permission_decorators import has_role
        if not has_role(request.user, 'user_manager'):
            return Response({'error': '只有用户管理员才能审批订单'}, status=status.HTTP_403_FORBIDDEN)
        
        order = PurchaseOrder.objects.get(order_number=order_number)

        # 检查状态是否为待审核
        if order.status != 'pending':
            return Response({'error': '只有待审核状态的订单才能审批'}, status=status.HTTP_400_BAD_REQUEST)

        # 创建审批记录
        approval = PurchaseApproval.objects.create(
            purchase_order=order,
            approver=request.user,
            result=request.data.get('result'),
            comment=request.data.get('comment', '')
        )

        # 更新订单状态
        if request.data.get('result') == 'approved':
            order.status = 'shipped'
        else:
            order.status = 'rejected'
        order.save()

        serializer = PurchaseApprovalSerializer(approval)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    except PurchaseOrder.DoesNotExist:
        return Response({'error': '采购订单不存在'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_purchase_return_order(request, return_order_number):
    """审批采购退货单"""
    try:
        # 检查用户权限
        from user.index.decorators.permission_decorators import has_role
        if not has_role(request.user, 'user_manager'):
            return Response({'error': '只有用户管理员才能审批退货单'}, status=status.HTTP_403_FORBIDDEN)
        
        return_order = PurchaseReturnOrder.objects.get(return_order_number=return_order_number)
        
        # 检查状态是否为待审核
        if return_order.status != 'pending':
            return Response({'error': '只有待审核状态的退货单才能审批'}, status=status.HTTP_400_BAD_REQUEST)
        
        # 创建审批记录
        approval = PurchaseReturnApproval.objects.create(
            return_order=return_order,
            approver=request.user,
            result=request.data.get('result'),
            comment=request.data.get('comment', '')
        )
        
        # 更新退货单状态
        if request.data.get('result') == 'approved':
            return_order.status = 'shipped'
        else:
            return_order.status = 'rejected'
        return_order.save()
        
        serializer = PurchaseReturnApprovalSerializer(approval)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
        
    except PurchaseReturnOrder.DoesNotExist:
        return Response({'error': '采购退货单不存在'}, status=status.HTTP_404_NOT_FOUND)


# ============== 采购推荐助手视图 ============== #
import json
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.memory import InMemorySaver
from .serializers import (
    ConversationSessionSerializer, ConversationMessageSerializer,
    ConversationCreateSerializer, MessageCreateSerializer, QuerySerializer
)
from .models import ConversationSession, ConversationMessage


# ========== 定义状态 ==========
class ProcurementState(TypedDict):
    query: str
    intent: Literal["query_db", "create_order", "other"]  # 用户意图
    db_result: str | None
    exec_result: str | None
    ai_result: str | None
    web_result: str | None
    purchase_order: dict | None


# ========== 初始化 ==========
model = init_chat_model(model="deepseek-chat", model_provider="deepseek")
search_tool = TavilySearch(max_results=3, topic="general")
conn = pymysql.connect(
    host="192.168.100.147",
    port=3306,
    user="kuaikuai",
    password="123456",
    database="company_info_db",
    cursorclass=pymysql.cursors.DictCursor
)


# ========== 定义节点 ==========
def classify_intent(state: ProcurementState):
    """根据用户输入判断意图"""
    prompt = f"""
    你是采购助手，请判断用户需求属于哪类：
    - 如果用户想要查数据库里的供应商/商品/订单 → 输出 "query_db"
    - 如果用户想要下单/生成采购订单 → 输出 "create_order"
    - 其他情况 → 输出 "other"

    用户输入: {state['query']}
    只返回一个标签。
    """
    result = model.invoke(prompt).content.strip().lower()
    if "order" in result or "create" in result or "采购" in state['query']:
        intent = "create_order"
    elif "query" in result or "查" in state['query']:
        intent = "query_db"
    else:
        intent = "other"
    return {"intent": intent}


def query_db(state: ProcurementState):
    """根据自然语言生成并执行SQL，返回数据库结果"""
    sql_str = ""
    ai_result = ""
    db = SQLDatabase.from_uri(
        'mysql+pymysql://kuaikuai:123456@192.168.100.147:3306/company_info_db'
    )
    chain = create_sql_query_chain(llm=model, db=db)
    query = model.invoke(f"请根据用户需求生成SQL查询需求，要求简单明了。：{state['query']}").content

    user_question = f"""
        请基于数据库中已有的表结构，生成一个SQL查询语句：
        1. 必须返回所有字段，使用 `SELECT *`。
        2. 必须关联外键。
        3. 严禁生成 INSERT / UPDATE / DELETE / CREATE / SET 等非查询语句。
        4. 只输出 SQL 语句本身，不要附加说明，也不要加 ```sql ``` 包裹。
        5.当请求是创建订单时只查询是否有相关商品。

        查询需求：{query}
        """

    try:
        # 1. 生成 SQL
        sql_str = chain.invoke({"question": user_question})
        if isinstance(sql_str, dict) and "result" in sql_str:
            sql_str = sql_str["result"]

        # 2. 清理多余前缀
        sql_str = re.sub(r"(?i)^sqlquery:\s*", "", sql_str).strip()
        sql_str = re.sub(r"^```sql\s*", "", sql_str, flags=re.IGNORECASE).strip()
        sql_str = re.sub(r"```$", "", sql_str).strip()

        # 3. 执行 SQL
        result = db.run(sql_str)
        ai_result = model.invoke(f"请根据数据库返回的信息{sql_str}，以及用户的请求信息{state['query']}，总结一个分析结果").content
    except Exception as e:
        result = {"error": f"查询失败: {str(e)}"}

    return {"db_result": sql_str, "exec_result": result, "ai_result": ai_result}


def web_search(state: ProcurementState):
    """联网搜索商品信息"""
    query = model.invoke(
        f"请根据用户需求生成联网搜索的关键词，简短（不超过100字）且包含主要商品名称，当请求是创建订单时只查询商品信息：{state['query']}").content
    # print("生成的联网搜索关键词:",query)
    results = search_tool.invoke({"query": query})
    # print("联网搜索结果:",results)
    return {"web_result": str(results)}


def create_order(state: ProcurementState):
    """生成采购订单"""
    prompt = f"""
    你是采购助手，根据以下信息生成采购订单 JSON。
    用户需求: {state['query']}
    数据库结果: {state['ai_result']}
    联网结果: {state['web_result']}

    返回 JSON，字段结构必须是：
    {{
      "order_number": "PO202401001",
      "supplier_code": "S001",
      "supplier_name": "供应商A",
      "warehouse": "北京仓库",
      "supplier_address":"北京市朝阳区",
      "contact_person":"张三",
      "contact_phone":"13800138000",
      "status":"draft",
      "create_by":2, //userid,
      "create_time":"2025-09-03T10:00:00Z",
      "expected_arrival_time": "2025-09-10T10:00:00Z",
      "items": [
        {{
          "product": 1,  // 商品ID，不是商品编码
          "product_name": "商品A",
          "unit": "件",
          "quantity": 10,
          "purchase_price": "100.00",
          "subtotal": "1000.00"
        }},
        {{
          "product": 2,
          "product_name": "商品B",
          "unit": "个",
          "quantity": 10,
          "purchase_price": "50.00",
          "subtotal": "500.00"
        }}
      ],
      "total_amount": "1500.00"
    }}

    ⚠️ 请严格输出 JSON，不要有多余解释。
    """
    text = model.invoke(prompt).content
    try:
        json_text = re.search(r'```json(.*?)```', text, re.DOTALL)
        print(json_text)
        json_str = json_text.group(1).strip() if json_text else text
        order = json.loads(json_str)
    except Exception:
        order = {"error": "订单生成失败", "raw": text}
    return {"purchase_order": order}


# ========== 构建图 ==========
graph = StateGraph(ProcurementState)

graph.add_node("classify_intent", classify_intent)
graph.add_node("query_db", query_db)
graph.add_node("web_search", web_search)
graph.add_node("create_order", create_order)

graph.set_entry_point("classify_intent")

# --- 分支逻辑 ---
# intent 分支：决定进入 query_db
graph.add_conditional_edges(
    "classify_intent",
    lambda state: state["intent"],
    {
        "query_db": "query_db",
        "create_order": "query_db",
        "other": END
    }
)

# 查询数据库后的分支
graph.add_conditional_edges(
    "query_db",
    lambda state: state["intent"],
    {
        "query_db": END,  # 只查数据库 → 直接结束
        "create_order": "web_search"  # 下单 → 继续走 web_search
    }
)

graph.add_edge("web_search", "create_order")
graph.add_edge("create_order", END)

# 编译
procurement_agent = graph.compile(checkpointer=InMemorySaver())


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_conversation(request):
    """创建聊天会话"""
    serializer = ConversationCreateSerializer(data=request.data)
    if serializer.is_valid():
        user_id = serializer.validated_data.get('user_id')
        user = request.user if not user_id else CustomUser.objects.get(id=user_id)

        session = ConversationSession.objects.create(user=user)
        return Response({
            'session_id': session.session_id
        }, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_conversation_history(request, session_id):
    """获取聊天历史记录"""
    try:
        session = ConversationSession.objects.get(session_id=session_id)
        serializer = ConversationSessionSerializer(session)
        return Response(serializer.data)
    except ConversationSession.DoesNotExist:
        return Response({'error': '会话不存在'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_user_conversations(request):
    """获取用户的所有会话"""
    sessions = ConversationSession.objects.filter(user=request.user).order_by('-updated_at')
    serializer = ConversationSessionSerializer(sessions, many=True)
    return Response(serializer.data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_message(request):
    """创建消息"""
    serializer = MessageCreateSerializer(data=request.data)
    if serializer.is_valid():
        try:
            session = ConversationSession.objects.get(session_id=serializer.validated_data['session_id'])
            message = ConversationMessage.objects.create(
                session=session,
                role=serializer.validated_data['role'],
                content=serializer.validated_data['content']
            )
            return Response(ConversationMessageSerializer(message).data, status=status.HTTP_201_CREATED)
        except ConversationSession.DoesNotExist:
            return Response({'error': '会话不存在'}, status=status.HTTP_404_NOT_FOUND)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def process_query(request):
    """处理用户查询"""
    serializer = QuerySerializer(data=request.data)

    if serializer.is_valid():
        session_id = serializer.validated_data['session_id']
        query = serializer.validated_data['query']

        try:
            # 获取会话
            session = ConversationSession.objects.get(session_id=session_id)

            # 保存用户消息
            user_message = ConversationMessage.objects.create(
                session=session,
                role='user',
                content=query
            )
            
            # 获取历史会话消息作为上下文（限制最近10条，避免上下文过长）
            history_messages = ConversationMessage.objects.filter(
                session=session
            ).order_by('created_at')[:10]
            
            # 构建上下文字符串
            context = """
            以下是当前会话的历史消息记录，请在回复时考虑这些上下文信息：
            """
            for message in history_messages:
                if message.role == 'user':
                    context += f"\n用户: {message.content}"
                else:
                    context += f"\n助手: {message.content}"
            
            # 调用代理，将会话历史作为上下文传递
            config = {"configurable": {"thread_id": session_id}}
            # 将上下文添加到查询中
            query_with_context = f"{context}\n\n现在用户的新问题是: {query}"
            response = procurement_agent.invoke({"query": query_with_context}, config=config)
            # print(result["purchase_order"])
            # 处理查询
            # response = procurement_assistant.process_user_query(session_id, query)
            # for msg in response:
            #     print(msg.content)
            #     print("*" * 200)
            # create_tool_response = json.loads(response[-2].content.replace('\\', ''))
            # ai_response = response[-1].content
            # 保存助手回复
            assistant_message = ConversationMessage.objects.create(
                session=session,
                role='assistant',
                content=response
            )

            # 构建返回数据
            response_data = {
                'session_id': session_id,
                'query': query,
                'response': response,
                # 'create_tool_response': create_tool_response,
                'user_message_id': user_message.message_id,
                'assistant_message_id': assistant_message.message_id
            }

            return Response(response_data)
        except ConversationSession.DoesNotExist:
            return Response({'error': '会话不存在'}, status=status.HTTP_404_NOT_FOUND)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)