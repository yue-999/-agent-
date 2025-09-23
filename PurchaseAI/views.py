import datetime

from dotenv import load_dotenv
from rest_framework import generics
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from PurchaseAI.utils.graph import procurement_agent
import urllib.parse
from django.conf import settings
import datetime

from PurchaseAI.utils.news import search_item_news, extract_and_classify_factors, generate_factor_chart
from user.index.pojo.userModels import CustomUser
from PurchaseAI.utils.models import PurchaseOrder, PurchaseReturnOrder, Supplier, Product, PurchaseApproval, \
    PurchaseReturnApproval, ConversationSession, ConversationMessage
from PurchaseAI.utils.price_history_models import ProductPriceHistory
from PurchaseAI.utils.serializers import (
    PurchaseOrderListSerializer, PurchaseReturnOrderListSerializer,
    PurchaseOrderDetailSerializer, PurchaseReturnOrderDetailSerializer,
    SupplierSerializer, ProductSerializer, PurchaseOrderForReturnSerializer,
    PurchaseOrderCreateSerializer, PurchaseReturnOrderCreateSerializer, PurchaseApprovalSerializer,
    PurchaseReturnApprovalSerializer, ConversationCreateSerializer, ConversationSessionSerializer,
    MessageCreateSerializer, ConversationMessageSerializer, QuerySerializer,
    ProductPriceSummarySerializer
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
def save_or_submit_purchase_order(request):
    """保存或提交采购订单：若订单不存在则创建，存在则修改内容；支持提交操作将订单状态变为待审核"""
    order_number = request.data.get('order_number')
    is_submit = request.data.get('is_submit', False)  # 是否提交订单
    
    try:
        # 尝试查找现有订单
        if order_number:
            order = PurchaseOrder.objects.get(order_number=order_number)
            # 检查订单状态是否允许修改
            if order.status not in ['draft', 'pending']:
                return Response({'error': '只有草稿和待审核状态的订单才能修改'}, status=status.HTTP_400_BAD_REQUEST)
            
            serializer = PurchaseOrderCreateSerializer(order, data=request.data, context={'request': request})
        else:
            # 创建新订单
            serializer = PurchaseOrderCreateSerializer(data=request.data, context={'request': request})
            
        if serializer.is_valid():
            order = serializer.save()
            
            # 如果是提交操作，将订单状态改为待审核
            if is_submit and order.status == 'draft':
                order.status = 'pending'
                order.save()
                
            # 返回订单详情
            detail_serializer = PurchaseOrderDetailSerializer(order)
            return Response(detail_serializer.data, status=status.HTTP_200_OK if order_number else status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    except PurchaseOrder.DoesNotExist:
        # 订单号不存在，创建新订单
        serializer = PurchaseOrderCreateSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            order = serializer.save()
            
            # 如果是提交操作，将订单状态改为待审核
            if is_submit and order.status == 'draft':
                order.status = 'pending'
                order.save()
                
            detail_serializer = PurchaseOrderDetailSerializer(order)
            return Response(detail_serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_or_submit_purchase_return_order(request):
    """保存或提交采购退单：若退单不存在则创建，存在则修改内容；支持提交操作将退单状态变为待审核"""
    return_order_number = request.data.get('return_order_number')
    is_submit = request.data.get('is_submit', False)  # 是否提交订单
    print(request)
    try:
        # 尝试查找现有退单
        if return_order_number:
            return_order = PurchaseReturnOrder.objects.get(return_order_number=return_order_number)
            # 检查退单状态是否允许修改
            if return_order.status not in ['draft', 'pending']:
                return Response({'error': '只有草稿和待审核状态的退单才能修改'}, status=status.HTTP_400_BAD_REQUEST)
            
            serializer = PurchaseReturnOrderCreateSerializer(return_order, data=request.data, context={'request': request})
        else:
            # 创建新退单
            serializer = PurchaseReturnOrderCreateSerializer(data=request.data, context={'request': request})
            
        if serializer.is_valid():
            return_order = serializer.save()
            
            # 如果是提交操作，将退单状态改为待审核
            if is_submit and return_order.status == 'draft':
                return_order.status = 'pending'
                return_order.save()
                
            # 返回退单详情
            detail_serializer = PurchaseReturnOrderDetailSerializer(return_order)
            return Response(detail_serializer.data, status=status.HTTP_200_OK if return_order_number else status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    except PurchaseReturnOrder.DoesNotExist:
        # 退单号不存在，创建新退单
        serializer = PurchaseReturnOrderCreateSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            return_order = serializer.save()
            
            # 如果是提交操作，将退单状态改为待审核
            if is_submit and return_order.status == 'draft':
                return_order.status = 'pending'
                return_order.save()
                
            detail_serializer = PurchaseReturnOrderDetailSerializer(return_order)
            return Response(detail_serializer.data, status=status.HTTP_201_CREATED)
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
            order.status = 'cancelled'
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
            return_order.status = 'cancelled'
        return_order.save()

        serializer = PurchaseReturnApprovalSerializer(approval)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    except PurchaseReturnOrder.DoesNotExist:
        return Response({'error': '采购退货单不存在'}, status=status.HTTP_404_NOT_FOUND)


# ============== 采购推荐助手视图 ============== #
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
            # 获取历史用户消息（只取用户的 query）
            history_messages = list(
                ConversationMessage.objects.filter(session=session, role='user')
                .order_by('created_at')
                .values_list('content', flat=True)
            )
            # 调用代理，将会话历史作为上下文传递
            config = {"configurable": {"thread_id": session_id}}
            response = procurement_agent.invoke({"query": query, "history": history_messages}, config=config)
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
                'user_message_id': user_message.message_id,
                'assistant_message_id': assistant_message.message_id
            }

            return Response(response_data)
        except ConversationSession.DoesNotExist:
            return Response({'error': '会话不存在'}, status=status.HTTP_404_NOT_FOUND)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def product_price_history(request):
    """
    根据商品名称查询价格历史数据，返回周、月商品价格趋势
    参数: product_name - 商品名称
    """
    # 导入decimal模块
    from decimal import Decimal, ConversionSyntax
    import statistics
    
    # 辅助函数：处理包含逗号的价格字符串
    def clean_price_string(price_str):
        """移除价格字符串中的逗号，返回可转换为Decimal的字符串"""
        if isinstance(price_str, str):
            # 移除所有逗号
            return price_str.replace(',', '')
        return price_str
    
    # 获取商品名称并进行URL解码以支持中文参数
    product_name_encoded = request.query_params.get('product_name')
    product_name = urllib.parse.unquote(product_name_encoded) if product_name_encoded else None
    
    if not product_name:
        return Response({'error': '商品名称不能为空'}, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        # 计算时间范围
        today = datetime.date.today()
        thirty_days_ago = today - datetime.timedelta(days=30)
        seven_days_ago = today - datetime.timedelta(days=7)
        one_day_ago = today - datetime.timedelta(days=1)
        one_week_ago = today - datetime.timedelta(days=7)
        one_month_ago = today - datetime.timedelta(days=30)
        
        # 今年开始日期
        current_year = today.year
        year_start_date = datetime.date(current_year, 1, 1)
        
        # 查询指定商品的价格历史数据
        product_data = ProductPriceHistory.objects.filter(product_name=product_name)
        
        if not product_data.exists():
            return Response({'error': f'未找到商品 {product_name} 的价格历史数据'}, status=status.HTTP_404_NOT_FOUND)
        
        # 获取所有数据并按爬取时间排序
        all_records = list(product_data.order_by('crawl_time'))
        
        # 获取最新数据
        latest_data = all_records[-1] if all_records else None
        
        if not latest_data:
            return Response({'error': f'未找到商品 {product_name} 的有效价格历史数据'}, status=status.HTTP_404_NOT_FOUND)
        
        # 计算今日均价，确保转换为Decimal类型
        try:
            today_avg_price = Decimal(clean_price_string(str(latest_data.avg_price)))
        except (ValueError, TypeError, ConversionSyntax):
            today_avg_price = Decimal('0.00')
        
        # 计算昨日均价（使用crawl_time字段过滤）
        yesterday_avg_price = today_avg_price  # 默认值
        yesterday_records = []
        for item in all_records:
            try:
                # 直接使用crawl_time字段（DateTimeField类型）
                if item.crawl_time.date() == one_day_ago:
                    yesterday_records.append(item)
            except Exception:
                continue
        
        if yesterday_records:
            # 取最新的一条昨日记录的价格，并转换为Decimal类型
            try:
                yesterday_avg_price = Decimal(clean_price_string(str(yesterday_records[-1].avg_price)))
            except (ValueError, TypeError, ConversionSyntax):
                yesterday_avg_price = today_avg_price
        
        # 计算价格变化
        price_change = today_avg_price - yesterday_avg_price
        
        # 获取近30天数据（使用crawl_time字段过滤）
        thirty_days_records = []
        for item in all_records:
            try:
                if item.crawl_time.date() >= thirty_days_ago:
                    thirty_days_records.append(item)
            except Exception:
                continue
        
        # 获取近30天最高价及时间
        max_price_30days = Decimal('0.00')
        max_price_date_30days = latest_data.crawl_time
        if thirty_days_records:
            # 使用自定义比较函数处理字符串价格值
            def get_price_decimal(record, price_field):
                try:
                    return Decimal(clean_price_string(str(getattr(record, price_field))))
                except (ValueError, TypeError, ConversionSyntax):
                    return Decimal('0.00')
                
            max_price_record = max(thirty_days_records, key=lambda x: get_price_decimal(x, 'high_price'))
            try:
                max_price_30days = Decimal(clean_price_string(str(max_price_record.high_price)))
            except (ValueError, TypeError, ConversionSyntax):
                max_price_30days = Decimal('0.00')
            # 直接使用数据库中的原始时间值，避免任何时区转换
            max_price_date_30days = max_price_record.date_time
        
        # 获取近30天最低价及时间
        min_price_30days = Decimal('0.00')
        min_price_date_30days = latest_data.crawl_time
        if thirty_days_records:
            min_price_record = min(thirty_days_records, key=lambda x: get_price_decimal(x, 'low_price'))
            try:
                min_price_30days = Decimal(clean_price_string(str(min_price_record.low_price)))
            except (ValueError, TypeError, ConversionSyntax):
                min_price_30days = Decimal('0.00')
            # 直接使用数据库中的原始时间值，避免任何时区转换
            min_price_date_30days = min_price_record.date_time
        
        # 使用爬取时间作为最后更新时间
        last_update_time = latest_data.crawl_time
        
        # 获取每周趋势数据（最近7天），使用crawl_time过滤
        weekly_trend = []
        for item in all_records:
            try:
                if item.crawl_time.date() >= seven_days_ago:
                    # 转换所有价格字段为Decimal类型，先处理逗号
                    try:
                        avg_price_decimal = Decimal(clean_price_string(str(item.avg_price)))
                    except (ValueError, TypeError, ConversionSyntax):
                        avg_price_decimal = Decimal('0.00')
                    
                    try:
                        low_price_decimal = Decimal(clean_price_string(str(item.low_price)))
                    except (ValueError, TypeError, ConversionSyntax):
                        low_price_decimal = Decimal('0.00')
                    
                    try:
                        high_price_decimal = Decimal(clean_price_string(str(item.high_price)))
                    except (ValueError, TypeError, ConversionSyntax):
                        high_price_decimal = Decimal('0.00')
                    
                    # 直接使用数据库中的原始时间值，避免任何时区转换
                    weekly_trend.append({
                        'date': item.date_time,
                        'avg_price': avg_price_decimal,
                        'low_price': low_price_decimal,
                        'high_price': high_price_decimal
                    })
            except Exception:
                continue
        
        # 获取每月趋势数据（最近30天），使用crawl_time过滤
        monthly_trend = []
        for item in all_records:
            try:
                if item.crawl_time.date() >= thirty_days_ago:
                    # 转换所有价格字段为Decimal类型，先处理逗号
                    try:
                        avg_price_decimal = Decimal(clean_price_string(str(item.avg_price)))
                    except (ValueError, TypeError, ConversionSyntax):
                        avg_price_decimal = Decimal('0.00')
                    
                    try:
                        low_price_decimal = Decimal(clean_price_string(str(item.low_price)))
                    except (ValueError, TypeError, ConversionSyntax):
                        low_price_decimal = Decimal('0.00')
                    
                    try:
                        high_price_decimal = Decimal(clean_price_string(str(item.high_price)))
                    except (ValueError, TypeError, ConversionSyntax):
                        high_price_decimal = Decimal('0.00')
                    
                    # 直接使用数据库中的原始时间值，避免任何时区转换
                    monthly_trend.append({
                        'date': item.date_time,
                        'avg_price': avg_price_decimal,
                        'low_price': low_price_decimal,
                        'high_price': high_price_decimal
                    })
            except Exception:
                continue
        
        # 1. 价格历史表现分析（近7天的涨跌情况）
        price_performance = {
            'up_days': 0,
            'down_days': 0,
            'trend': 'stable',
            'description': ''
        }
        
        if len(weekly_trend) > 1:
            # 按日期排序
            sorted_weekly = sorted(weekly_trend, key=lambda x: x['date'])
            for i in range(1, len(sorted_weekly)):
                prev_price = sorted_weekly[i-1]['avg_price']
                current_price = sorted_weekly[i]['avg_price']
                if current_price > prev_price:
                    price_performance['up_days'] += 1
                elif current_price < prev_price:
                    price_performance['down_days'] += 1
            
            # 判断趋势
            if price_performance['up_days'] > price_performance['down_days']:
                price_performance['trend'] = 'up'
                price_performance['description'] = f'近7天{price_performance["up_days"]}涨{price_performance["down_days"]}跌，呈上涨趋势'
            elif price_performance['up_days'] < price_performance['down_days']:
                price_performance['trend'] = 'down'
                price_performance['description'] = f'近7天{price_performance["up_days"]}涨{price_performance["down_days"]}跌，呈下跌趋势'
            else:
                price_performance['description'] = f'近7天{price_performance["up_days"]}涨{price_performance["down_days"]}跌，呈平稳趋势'
        
        # 2. 历史价格对比（上周同期和上月同期）
        price_comparison = []
        
        # 查找上周同期数据
        one_week_ago_records = [r for r in all_records if r.crawl_time.date() == one_week_ago]
        if one_week_ago_records:
            try:
                week_ago_price = Decimal(clean_price_string(str(one_week_ago_records[-1].avg_price)))
                week_change_percent = ((today_avg_price - week_ago_price) / week_ago_price * 100) if week_ago_price > 0 else 0
                week_change_sign = '↑' if week_change_percent > 0 else '↓'
                
                price_comparison.append({
                    'period': '与上周同期对比',
                    'date': one_week_ago_records[-1].date_time,
                    'change_sign': week_change_sign,
                    'change_percent': abs(round(week_change_percent, 2)),
                    'base_price': week_ago_price
                })
            except Exception:
                pass
        
        # 查找上月同期数据
        one_month_ago_records = [r for r in all_records if r.crawl_time.date() == one_month_ago]
        if one_month_ago_records:
            try:
                month_ago_price = Decimal(clean_price_string(str(one_month_ago_records[-1].avg_price)))
                month_change_percent = ((today_avg_price - month_ago_price) / month_ago_price * 100) if month_ago_price > 0 else 0
                month_change_sign = '↑' if month_change_percent > 0 else '↓'
                
                price_comparison.append({
                    'period': '与上月同期对比',
                    'date': one_month_ago_records[-1].date_time,
                    'change_sign': month_change_sign,
                    'change_percent': abs(round(month_change_percent, 2)),
                    'base_price': month_ago_price
                })
            except Exception:
                pass
        
        # 3. 价格极值记录（今年以来的最高价和最低价）
        year_records = [r for r in all_records if r.crawl_time.date() >= year_start_date]
        price_extremes = {
            'year_high': {
                'price': Decimal('0.00'),
                'date': '',
                'percentage': 0,
                'formatted_price': '0元/吨'
            },
            'year_low': {
                'price': Decimal('0.00'),
                'date': '',
                'percentage': 0,
                'formatted_price': '0元/吨'
            }
        }
        
        if year_records:
            # 计算今年最高价
            def get_high_price(record):
                try:
                    return Decimal(clean_price_string(str(record.high_price)))
                except Exception:
                    return Decimal('0.00')
            
            def get_low_price(record):
                try:
                    return Decimal(clean_price_string(str(record.low_price)))
                except Exception:
                    return Decimal('0.00')
            
            year_high_record = max(year_records, key=get_high_price)
            year_low_record = min(year_records, key=get_low_price)
            
            try:
                year_high_price = Decimal(clean_price_string(str(year_high_record.high_price)))
                year_low_price = Decimal(clean_price_string(str(year_low_record.low_price)))
                
                # 计算与当前价格的百分比差异
                high_percentage = ((year_high_price - today_avg_price) / today_avg_price * 100) if today_avg_price > 0 else 0
                low_percentage = ((today_avg_price - year_low_price) / today_avg_price * 100) if today_avg_price > 0 else 0
                
                # 格式化价格（使用数据库中的单位信息）
                price_unit = latest_data.tips if latest_data.tips else '元/吨'
                
                price_extremes['year_high'] = {
                    'price': year_high_price,
                    'date': year_high_record.date_time,
                    'percentage': round(high_percentage, 2),
                    'formatted_price': f'{year_high_price} {price_unit}'
                }
                
                price_extremes['year_low'] = {
                    'price': year_low_price,
                    'date': year_low_record.date_time,
                    'percentage': round(low_percentage, 2),
                    'formatted_price': f'{year_low_price} {price_unit}'
                }
            except Exception:
                pass
        
        # 4. 价格波动分析（最近30天）
        price_volatility = {
            'current_price': today_avg_price,
            'amplitude_percent': 0,
            'standard_deviation': 0
        }
        
        if thirty_days_records:
            try:
                # 计算价格振幅百分比
                price_list = []
                for record in thirty_days_records:
                    try:
                        price = Decimal(clean_price_string(str(record.avg_price)))
                        if price > 0:
                            price_list.append(float(price))
                    except Exception:
                        continue
                
                if price_list:
                    # 计算标准差
                    std_dev = statistics.stdev(price_list) if len(price_list) > 1 else 0
                    
                    # 计算振幅百分比
                    max_price = max(price_list)
                    min_price = min(price_list)
                    avg_price = statistics.mean(price_list)
                    amplitude = ((max_price - min_price) / avg_price * 100) if avg_price > 0 else 0
                    
                    price_volatility = {
                        'current_price': today_avg_price,
                        'amplitude_percent': round(amplitude, 2),
                        'standard_deviation': round(std_dev, 2)
                    }
            except Exception:
                pass
        
        # 5. 价格区间分布列表
        price_distribution = []
        
        if thirty_days_records:
            try:
                # 收集所有有效价格
                valid_prices = []
                for record in thirty_days_records:
                    try:
                        price = Decimal(clean_price_string(str(record.avg_price)))
                        if price > 0:
                            valid_prices.append(float(price))
                    except Exception:
                        continue
                
                if valid_prices:
                    # 计算价格区间（简单分为5个区间）
                    min_valid_price = min(valid_prices)
                    max_valid_price = max(valid_prices)
                    price_range = max_valid_price - min_valid_price
                    interval_size = price_range / 5
                    
                    # 初始化区间计数器
                    intervals = [(min_valid_price + i*interval_size, min_valid_price + (i+1)*interval_size) for i in range(5)]
                    interval_counts = [0] * 5
                    
                    # 统计每个区间的天数
                    for price in valid_prices:
                        for i, (lower, upper) in enumerate(intervals):
                            if lower <= price < upper:
                                interval_counts[i] += 1
                                break
                        # 处理最大值
                        if price == max_valid_price:
                            interval_counts[-1] += 1
                    
                    # 构建区间分布数据
                    for i, (lower, upper) in enumerate(intervals):
                        price_distribution.append({
                            'interval': f'{round(lower, 2)}-{round(upper, 2)}',
                            'days': interval_counts[i]
                        })
            except Exception:
                pass
        
        # 集成新闻搜索和影响因素分析功能
        # 搜索相关新闻
        news_data = search_item_news(product_name)
        
        import logging
        
        # 构建响应数据，包含价格单位信息和新闻分析结果
        response_data = {
            'product_name': product_name,
            'news_analysis_data': news_data,  # 更改字段名并移到前面，确保JSON解析器不会忽略它
            'last_update_time': last_update_time,
            'current_avg_price': today_avg_price,
            'price_change_from_yesterday': price_change,
            'max_price_30days': max_price_30days,
            'max_price_date_30days': max_price_date_30days,
            'min_price_30days': min_price_30days,
            'min_price_date_30days': min_price_date_30days,
            'weekly_trend': weekly_trend,
            'monthly_trend': monthly_trend,
            'price_unit': latest_data.tips,  # 添加价格单位信息
            # 新增的数据分析字段
            'price_performance': price_performance,
            'price_comparison': price_comparison,
            'price_extremes': price_extremes,
            'price_volatility': price_volatility,
            'price_distribution': price_distribution
        }
        return Response(response_data, status=status.HTTP_200_OK)
    except Exception as e:
        import logging
        logging.error(f"API error: {str(e)}")
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)