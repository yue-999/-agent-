from datetime import datetime, timedelta

from dotenv import load_dotenv
from rest_framework import generics
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from user.index.pojo.userModels import CustomUser
from .models import PurchaseOrder, PurchaseReturnOrder, Supplier, Product, PurchaseOrderItem, PurchaseReceipt, \
    PurchasePayment
from .serializers import (
    PurchaseOrderListSerializer, PurchaseReturnOrderListSerializer,
    PurchaseOrderDetailSerializer, PurchaseReturnOrderDetailSerializer,
    SupplierSerializer, ProductSerializer, PurchaseOrderForReturnSerializer,
    PurchaseOrderCreateSerializer, PurchaseReturnOrderCreateSerializer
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


# ============== 采购推荐助手视图 ============== #
import json
from langchain.chat_models import init_chat_model
from langchain_tavily import TavilySearch
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.prebuilt import create_react_agent
from langchain.tools import Tool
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
            Tool.from_function(
                func=self.query_by_warehouse,
                name="query_by_warehouse",
                description="按仓库名称查询采购订单和收货信息"
            ),
            Tool.from_function(
                func=self.query_by_supplier,
                name="query_by_supplier",
                description="按供应商名称查询采购历史和绩效"
            ),
            Tool.from_function(
                func=self.query_by_product,
                name="query_by_product",
                description="按产品名称查询采购历史和价格趋势"
            ),
            Tool.from_function(
                func=self.query_supplier_performance,
                name="query_supplier_performance",
                description="查询供应商绩效数据"
            ),
            Tool.from_function(
                func=self.query_receiving_info,
                name="query_receiving_info",
                description="查询收货信息，可按订单号或仓库筛选"
            ),
            Tool.from_function(
                func=self.query_payment_info,
                name="query_payment_info",
                description="查询付款信息，可按订单号或供应商筛选"
            ),
            Tool.from_function(
                func=self.query_all_purchase_orders,
                name="query_all_purchase_orders",
                description="查询所有采购订单信息（采购订单号、供应商编码、供应商名称、收货仓库、创建时间）"
            ),
            Tool.from_function(
                func=self.query_purchase_order_detail,
                name="query_purchase_order_detail",
                description="根据采购订单号查询详细信息（采购订单号、供应商编号、供应商名称、供应商地址、供应商联系人、商品信息列表、合计）"
            ),
            Tool.from_function(
                func=self.query_all_warehouses,
                name="query_all_warehouses",
                description="查询所有发货仓库，此工具不需要任何参数"
            ),
            Tool.from_function(
                func=self.create_purchase_order,
                name="create_purchase_order",
                description="创建采购订单。必需参数：supplier_code（供应商编码）、warehouse（仓库名称）、items_data（商品列表，格式：[{'product_code': 'P001', 'quantity': 100}]）。请使用JSON格式一次性传递所有参数。"
            ),
            Tool.from_function(
                func=self.get_purchase_order_context,
                name="get_purchase_order_context",
                description="获取采购订单上下文信息，包括所有仓库、所有采购订单和订单详情。此工具不需要任何参数，一次性返回所有相关信息，避免多次调用。"
            )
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

    def query_all_purchase_orders(self, _):
        """查询所有采购订单信息"""
        try:
            purchase_orders = PurchaseOrder.objects.all().order_by('-create_time')
            data = [{
                'order_number': order.order_number,
                'supplier_code': order.supplier.supplier_code,
                'supplier_name': order.supplier.supplier_name,
                'warehouse': order.warehouse,
                'create_time': order.create_time.strftime('%Y-%m-%d %H:%M:%S'),
                'status': order.get_status_display()
            } for order in purchase_orders]

            return json.dumps({
                'orders_count': len(data),
                'orders': data
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def query_purchase_order_detail(self, order_number):
        """根据采购订单号查询详细信息"""
        try:
            purchase_order = PurchaseOrder.objects.get(order_number=order_number)

            # 获取商品信息列表
            items_data = [{
                'product_code': item.product.product_code,
                'product_name': item.product.product_name,
                'unit': item.product.unit,
                'quantity': item.quantity,
                'purchase_unit': item.product.unit,  # 采购单位与商品单位相同
                'subtotal': float(item.subtotal),
                'return_reason': ''  # 退款原因，默认为空
            } for item in purchase_order.items.all()]

            # 计算合计金额
            total_amount = sum(item.subtotal for item in purchase_order.items.all() if item.subtotal)

            data = {
                'order_number': purchase_order.order_number,
                'supplier_code': purchase_order.supplier.supplier_code,
                'supplier_name': purchase_order.supplier.supplier_name,
                'supplier_address': purchase_order.supplier.address or '',
                'supplier_contact': purchase_order.supplier.contact_person or '',
                'warehouse': purchase_order.warehouse,
                'create_time': purchase_order.create_time.strftime('%Y-%m-%d %H:%M:%S'),
                'items': items_data,
                'total_amount': float(total_amount)
            }

            return json.dumps(data, ensure_ascii=False)
        except PurchaseOrder.DoesNotExist:
            return json.dumps({'error': f'未找到采购订单: {order_number}'}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def query_all_warehouses(self, _):
        """查询所有发货仓库"""
        try:
            # 从现有采购订单中提取唯一的仓库信息
            warehouses = PurchaseOrder.objects.values_list('warehouse', flat=True).distinct()

            data = [{
                'warehouse_name': warehouse,
                'warehouse_code': warehouse  # 如果没有单独的仓库编码，使用名称作为编码
            } for warehouse in warehouses if warehouse]

            return json.dumps({
                'warehouses_count': len(data),
                'warehouses': data
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def get_purchase_order_context(self, _):
        """获取采购订单上下文信息（仓库、订单列表、订单详情）"""
        try:
            # 获取所有仓库信息
            warehouses_result = self.query_all_warehouses(None)
            warehouses_data = json.loads(warehouses_result)

            # 获取所有采购订单信息
            orders_result = self.query_all_purchase_orders(None)
            orders_data = json.loads(orders_result)

            # 获取订单详情（取前5个订单作为示例）
            order_details = []
            if orders_data.get('orders_count', 0) > 0:
                for order in orders_data['orders'][:5]:  # 限制获取前5个订单详情
                    detail_result = self.query_purchase_order_detail(order['order_number'])
                    detail_data = json.loads(detail_result)
                    if 'error' not in detail_data:
                        order_details.append(detail_data)

            return json.dumps({
                'warehouses': warehouses_data,
                'purchase_orders': orders_data,
                'order_details': order_details,
                'summary': {
                    'total_warehouses': warehouses_data.get('warehouses_count', 0),
                    'total_orders': orders_data.get('orders_count', 0),
                    'orders_with_details': len(order_details)
                }
            }, ensure_ascii=False)

        except Exception as e:
            return json.dumps({'error': str(e)}, ensure_ascii=False)

    def create_purchase_order(self, supplier_code, warehouse=None, items_data=None):
        """创建采购订单"""
        try:
            import json
            import ast

            # 处理不同的参数格式
            if warehouse is None and items_data is None:
                # 可能是单个JSON字符串参数
                if isinstance(supplier_code, str) and supplier_code.strip():
                    # 尝试解析JSON格式
                    if supplier_code.strip().startswith('{'):
                        try:
                            params = json.loads(supplier_code)
                            supplier_code = params.get('supplier_code', '')
                            warehouse = params.get('warehouse', '')
                            items_data = params.get('items_data', [])
                        except json.JSONDecodeError:
                            # 如果不是JSON，尝试解析逗号分隔格式
                            parts = supplier_code.split(',')
                            if len(parts) >= 3:
                                supplier_code = parts[0].strip()
                                warehouse = parts[1].strip()
                                # 尝试解析items_data部分
                                items_str = ','.join(parts[2:])
                                try:
                                    items_data = ast.literal_eval(items_str)
                                except (ValueError, SyntaxError):
                                    items_data = []
                    else:
                        # 可能是逗号分隔格式
                        parts = supplier_code.split(',')
                        if len(parts) >= 3:
                            supplier_code = parts[0].strip()
                            warehouse = parts[1].strip()
                            items_str = ','.join(parts[2:])
                            try:
                                items_data = ast.literal_eval(items_str)
                            except (ValueError, SyntaxError):
                                items_data = []

            # 验证必需参数
            if not supplier_code or not warehouse or not items_data:
                return json.dumps({'error': '缺少必需参数：supplier_code、warehouse或items_data'}, ensure_ascii=False)

            from .models import Supplier, Product
            import uuid

            # 获取供应商
            try:
                supplier = Supplier.objects.get(supplier_code=supplier_code)
            except Supplier.DoesNotExist:
                return json.dumps({'error': f'未找到供应商: {supplier_code}'}, ensure_ascii=False)

            # 生成采购订单号（临时号，用于前端显示）
            order_number = f'PO{str(uuid.uuid4())[:8].upper()}'

            # 计算总金额
            total_amount = 0
            for item in items_data:
                try:
                    product = Product.objects.get(product_code=item['product_code'])
                    # 计算商品小计（单价 * 数量）- 使用正确的字段名称
                    subtotal = float(product.purchase_price) * int(item['quantity'])  # 修改这里
                    total_amount += subtotal
                except Product.DoesNotExist:
                    continue

            # 返回订单信息给前端确认（不创建数据库记录）
            return json.dumps({
                'success': True,
                'order_info': {
                    'order_number': order_number,
                    'supplier_code': supplier_code,
                    'supplier_name': supplier.supplier_name,
                    'supplier_address': supplier.address or '',
                    'supplier_contact': supplier.contact_person or '',
                    'status': 'draft',  # 单据状态（默认草稿）
                    'order_person': '系统用户',  # 下单人（需要从请求中获取实际用户）
                    'warehouse': warehouse,
                    'create_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),  # 订单创建时间
                    'expected_arrival_time': (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'),
                    # 预期到货时间（默认7天后）
                    'items': [{
                        'product_code': item['product_code'],
                        'product_name': product.product_name if 'product' in locals() else '未知商品',
                        'product_unit': product.unit if 'product' in locals() else '个',
                        'quantity': item['quantity'],
                        'purchase_price': float(product.purchase_price) if 'product' in locals() else 0.0,
                        'subtotal': subtotal
                    } for item in items_data],
                    'total_amount': total_amount
                },
                'message': '请确认采购订单信息，确认后将通过专门接口创建订单'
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
        1. query_by_warehouse - 按仓库名称查询采购订单和收货信息（需要仓库名称参数）
        2. query_by_supplier - 按供应商名称查询采购历史和绩效（需要供应商名称参数）
        3. query_by_product - 按产品名称查询采购历史和价格趋势（需要产品名称参数）
        4. query_supplier_performance - 查询供应商绩效数据（需要供应商名称参数）
        5. query_receiving_info - 查询收货信息，可按订单号或仓库筛选（需要订单号参数）
        6. query_payment_info - 查询付款信息，可按订单号或供应商筛选（需要订单号参数）
        7. query_all_purchase_orders - 查询所有采购订单信息（不需要参数）
        8. query_purchase_order_detail - 根据采购订单号查询详细信息（需要订单号参数）
        9. query_all_warehouses - 查询所有发货仓库（不需要参数）
        10. create_purchase_order - 创建采购订单（需要供应商编码、仓库名称、商品信息列表三个参数）
        11. web_search - 搜索市场信息（需要搜索查询参数）
        
        重要提示：
        - 当用户要求创建采购订单时，请一次性收集所有必需信息：供应商编码、仓库名称、商品列表
        - 商品列表格式：[{'product_code': '', 'quantity': }, {'product_code': '', 'quantity': }]
        - 使用JSON格式一次性传递所有参数给create_purchase_order工具，避免多次调用
        - 这样可以减少API调用次数，降低开支
        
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
            {"configurable": {"thread_id": session_id}, "recursion_limit": 50}
        )
        # 取最后一条 AIMessage 的 content
        # ai_response = response["messages"][-1].content
        ai_response = response["messages"]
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
            create_tool_response = json.loads(response[-2].content.replace('\\', ''))
            ai_response = response[-1].content
            # 保存助手回复
            assistant_message = ConversationMessage.objects.create(
                session=session,
                role='assistant',
                content=ai_response
            )

            # 构建返回数据
            response_data = {
                'session_id': session_id,
                'query': query,
                'response': ai_response,
                'create_tool_response': create_tool_response,
                'user_message_id': user_message.message_id,
                'assistant_message_id': assistant_message.message_id
            }

            return Response(response_data)
        except ConversationSession.DoesNotExist:
            return Response({'error': '会话不存在'}, status=status.HTTP_404_NOT_FOUND)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
