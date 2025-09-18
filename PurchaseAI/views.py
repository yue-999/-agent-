from dotenv import load_dotenv
from rest_framework import generics
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from PurchaseAI.utils.graph import procurement_agent
from user.index.pojo.userModels import CustomUser
from PurchaseAI.utils.models import PurchaseOrder, PurchaseReturnOrder, Supplier, Product, PurchaseApproval, \
    PurchaseReturnApproval, ConversationSession, ConversationMessage
from PurchaseAI.utils.serializers import (
    PurchaseOrderListSerializer, PurchaseReturnOrderListSerializer,
    PurchaseOrderDetailSerializer, PurchaseReturnOrderDetailSerializer,
    SupplierSerializer, ProductSerializer, PurchaseOrderForReturnSerializer,
    PurchaseOrderCreateSerializer, PurchaseReturnOrderCreateSerializer, PurchaseApprovalSerializer,
    PurchaseReturnApprovalSerializer, ConversationCreateSerializer, ConversationSessionSerializer,
    MessageCreateSerializer, ConversationMessageSerializer, QuerySerializer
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