from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status

from user.index.pojo.userModels import CustomUser
from .models import PurchaseOrder, PurchaseReturnOrder, Supplier, Product, PurchaseOrderItem, PurchaseReceipt, \
    PurchasePayment
from .serializers import (
    PurchaseOrderListSerializer, PurchaseReturnOrderListSerializer,
    PurchaseOrderDetailSerializer, PurchaseReturnOrderDetailSerializer,
    SupplierSerializer, ProductSerializer, PurchaseOrderForReturnSerializer,
    PurchaseOrderCreateSerializer, PurchaseReturnOrderCreateSerializer
)
from dotenv import load_dotenv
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


# ============== 采购推荐助手视图 ============== #
import uuid
import json
from langchain.chat_models import init_chat_model
from langchain_tavily import TavilySearch
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.prebuilt import create_react_agent
from django.conf import settings
from .serializers import (
    ConversationSessionSerializer, ConversationMessageSerializer,
    ConversationCreateSerializer, MessageCreateSerializer, QuerySerializer
)
from .models import ConversationSession, ConversationMessage


class ProcurementTools:
    """采购工具类"""
    def __init__(self):
        pass

    def get_tools(self):
        """获取工具列表"""
        return [
            self.query_by_warehouse,
            self.query_by_supplier,
            self.query_by_product,
            self.query_supplier_performance,
            self.query_receiving_info,
            self.query_payment_info
        ]

    def query_by_warehouse(self, warehouse_name):
        """按仓库查询采购历史"""
        try:
            purchase_orders = PurchaseOrder.objects.filter(warehouse__icontains=warehouse_name)
            data = [{
                'order_number': order.order_number,
                'supplier': order.supplier.supplier_name,
                'create_time': order.create_time.strftime('%Y-%m-%d %H:%M:%S'),
                'status': order.get_status_display(),
                'items': [{
                    'product': item.product.product_name,
                    'quantity': item.quantity,
                    'price': float(item.product.purchase_price),
                    'subtotal': float(item.subtotal)
                } for item in order.items.all()]
            } for order in purchase_orders]
            return json.dumps({
                'warehouse': warehouse_name,
                'orders_count': len(data),
                'orders': data
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def query_by_supplier(self, supplier_name):
        """按供应商查询采购历史"""
        try:
            suppliers = Supplier.objects.filter(supplier_name__icontains=supplier_name)
            if not suppliers.exists():
                return json.dumps({'error': f'未找到供应商: {supplier_name}'}, ensure_ascii=False)
            
            supplier = suppliers.first()
            purchase_orders = PurchaseOrder.objects.filter(supplier=supplier)
            
            data = [{
                'order_number': order.order_number,
                'warehouse': order.warehouse,
                'create_time': order.create_time.strftime('%Y-%m-%d %H:%M:%S'),
                'status': order.get_status_display(),
                'items': [{
                    'product': item.product.product_name,
                    'quantity': item.quantity,
                    'price': float(item.product.purchase_price),
                    'subtotal': float(item.subtotal)
                } for item in order.items.all()]
            } for order in purchase_orders]
            
            return json.dumps({
                'supplier': supplier.supplier_name,
                'supplier_code': supplier.supplier_code,
                'orders_count': len(data),
                'orders': data
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def query_by_product(self, product_name):
        """按产品查询采购历史"""
        try:
            products = Product.objects.filter(product_name__icontains=product_name)
            if not products.exists():
                return json.dumps({'error': f'未找到产品: {product_name}'}, ensure_ascii=False)
            
            product = products.first()
            order_items = PurchaseOrderItem.objects.filter(product=product)
            
            data = [{
                'order_number': item.purchase_order.order_number,
                'supplier': item.purchase_order.supplier.supplier_name,
                'warehouse': item.purchase_order.warehouse,
                'create_time': item.purchase_order.create_time.strftime('%Y-%m-%d %H:%M:%S'),
                'quantity': item.quantity,
                'price': float(item.product.purchase_price),
                'subtotal': float(item.subtotal)
            } for item in order_items]
            
            return json.dumps({
                'product': product.product_name,
                'product_code': product.product_code,
                'unit': product.unit,
                'current_price': float(product.purchase_price),
                'orders_count': len(data),
                'orders': data
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def query_supplier_performance(self, supplier_name):
        """查询供应商绩效数据"""
        try:
            suppliers = Supplier.objects.filter(supplier_name__icontains=supplier_name)
            if not suppliers.exists():
                return json.dumps({'error': f'未找到供应商: {supplier_name}'}, ensure_ascii=False)
            
            supplier = suppliers.first()
            purchase_orders = PurchaseOrder.objects.filter(supplier=supplier)
            
            # 计算绩效指标
            total_orders = purchase_orders.count()
            completed_orders = purchase_orders.filter(status='completed').count()
            cancelled_orders = purchase_orders.filter(status='cancelled').count()
            
            # 计算平均交付时间（简化版）
            avg_delivery_days = 7  # 示例值，实际应从收货记录计算
            
            return json.dumps({
                'supplier': supplier.supplier_name,
                'supplier_code': supplier.supplier_code,
                'total_orders': total_orders,
                'completed_orders': completed_orders,
                'cancelled_orders': cancelled_orders,
                'completion_rate': round(completed_orders / total_orders * 100, 2) if total_orders > 0 else 0,
                'avg_delivery_days': avg_delivery_days
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def query_receiving_info(self, order_number):
        """查询收货信息"""
        try:
            try:
                purchase_order = PurchaseOrder.objects.get(order_number=order_number)
            except PurchaseOrder.DoesNotExist:
                return json.dumps({'error': f'未找到采购订单: {order_number}'}, ensure_ascii=False)
            
            receipts = PurchaseReceipt.objects.filter(purchase_order=purchase_order)
            
            data = [{
                'receipt_number': receipt.receipt_number,
                'logistics_company': receipt.logistics_company,
                'receiver': receipt.receiver.username,
                'receive_time': receipt.receive_time.strftime('%Y-%m-%d %H:%M:%S'),
                'received_quantity': receipt.received_quantity
            } for receipt in receipts]
            
            return json.dumps({
                'order_number': order_number,
                'receipts_count': len(data),
                'receipts': data
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def query_payment_info(self, order_number):
        """查询付款信息"""
        try:
            try:
                purchase_order = PurchaseOrder.objects.get(order_number=order_number)
            except PurchaseOrder.DoesNotExist:
                return json.dumps({'error': f'未找到采购订单: {order_number}'}, ensure_ascii=False)
            
            payments = PurchasePayment.objects.filter(purchase_order=purchase_order)
            
            data = [{
                'payment_number': payment.payment_number,
                'payment_amount': float(payment.payment_amount),
                'payment_time': payment.payment_time.strftime('%Y-%m-%d %H:%M:%S'),
                'payer': payment.payer.username
            } for payment in payments]
            
            return json.dumps({
                'order_number': order_number,
                'payments_count': len(data),
                'payments': data
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)


class ProcurementAssistant:
    """采购助手类"""
    def __init__(self):
        # 初始化工具类
        self.procurement_tools = ProcurementTools()

        # 初始化AI模型
        self.model = init_chat_model(model="deepseek-chat", model_provider="deepseek")

        # 初始化工具
        self.tools = self.procurement_tools.get_tools() + [
            TavilySearch(max_results=3, topic="general")  # 市场搜索工具
        ]

        # 系统提示 - 指导AI如何使用工具
        self.system_prompt = """
        你是专业的采购分析助手，专门帮助企业进行采购决策。你可以使用多种工具获取数据来回答用户问题。

        可用工具:
        1. query_by_warehouse - 按仓库查询采购历史
        2. query_by_supplier - 按供应商查询采购历史
        3. query_by_product - 按产品查询采购历史
        4. query_supplier_performance - 查询供应商绩效数据
        5. query_receiving_info - 查询收货信息
        6. query_payment_info - 查询付款信息
        7. web_search - 搜索市场信息

        工作流程:
        1. 分析用户查询，确定需要哪些数据
        2. 选择合适的工具获取数据
        3. 结合多源数据进行分析
        4. 提供全面的采购建议

        输出要求: 提供清晰、结构化的分析结果和建议。
        """

        # 初始化智能体
        self.agent = create_react_agent(
            model=self.model,
            tools=self.tools,
            prompt=self.system_prompt,
            checkpointer=InMemorySaver()
        )

    def process_user_query(self, session_id, user_query):
        """处理用户查询"""
        # 调用AI智能体
        response = self.agent.invoke(
            {"messages": [{"role": "user", "content": user_query}]},
            {"configurable": {"thread_id": session_id}}
        )
        # print("AI Response:", response)
        # 取最后一条 AIMessage 的 content
        ai_response = response["messages"][-1].content

        return ai_response


# 创建全局采购助手实例
procurement_assistant = ProcurementAssistant()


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
            
            # 处理查询
            response = procurement_assistant.process_user_query(session_id, query)
            
            # 保存助手回复
            assistant_message = ConversationMessage.objects.create(
                session=session,
                role='assistant',
                content=response
            )
            
            return Response({
                'session_id': session_id,
                'query': query,
                'response': response,
                'user_message_id': user_message.message_id,
                'assistant_message_id': assistant_message.message_id
            })
        except ConversationSession.DoesNotExist:
            return Response({'error': '会话不存在'}, status=status.HTTP_404_NOT_FOUND)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


