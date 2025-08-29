from rest_framework import serializers
from .models import (
    PurchaseOrder, Supplier, PurchaseReturnOrder, PurchaseOrderItem,
    PurchaseReceipt, PurchaseApproval, PurchasePayment, PurchaseReturnItem,
    PurchaseReturnLogistics, PurchaseReturnApproval, PurchaseReturnRefund, Product,
    ConversationSession, ConversationMessage
)


class PurchaseOrderListSerializer(serializers.ModelSerializer):
    """采购订单列表序列化器"""
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    supplier_code = serializers.CharField(source='supplier.supplier_code', read_only=True)

    class Meta:
        model = PurchaseOrder
        fields = [
            'id',
            'order_number',
            'supplier_name',
            'supplier_code',
            'warehouse',
            'create_time',
            'status',
            'buyer'
        ]


class PurchaseReturnOrderListSerializer(serializers.ModelSerializer):
    """采购退单列表序列化器"""
    purchase_order_number = serializers.CharField(source='purchase_order.order_number', read_only=True)
    supplier_name = serializers.CharField(source='purchase_order.supplier.supplier_name', read_only=True)
    supplier_code = serializers.CharField(source='purchase_order.supplier.supplier_code', read_only=True)

    class Meta:
        model = PurchaseReturnOrder
        fields = [
            'id',
            'return_order_number',
            'purchase_order_number',
            'supplier_name',
            'supplier_code',
            'warehouse',
            'return_amount',
            'create_time',
            'status'
        ]


class PurchaseOrderItemSerializer(serializers.ModelSerializer):
    """采购订单商品明细序列化器"""
    product_code = serializers.CharField(write_only=True)
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    unit = serializers.CharField(source='product.unit', read_only=True)
    purchase_price = serializers.DecimalField(source='product.purchase_price', max_digits=10, decimal_places=2,
                                              read_only=True)

    class Meta:
        model = PurchaseOrderItem
        fields = ['product_code', 'product_name', 'unit', 'quantity', 'purchase_price', 'subtotal']

    def create(self, validated_data):
        from .models import Product
        
        product_code = validated_data.pop('product_code')
        
        # 获取商品对象
        try:
            product = Product.objects.get(product_code=product_code)
        except Product.DoesNotExist:
            raise serializers.ValidationError({"product_code": "商品不存在"})
        
        validated_data['product'] = product
        return super().create(validated_data)


class PurchaseReceiptSerializer(serializers.ModelSerializer):
    """收货信息序列化器"""
    receiver_name = serializers.CharField(source='receiver.username', read_only=True)

    class Meta:
        model = PurchaseReceipt
        fields = ['receipt_number', 'logistics_company', 'receiver_name', 'receiver_phone', 'receive_time',
                  'received_quantity']


class PurchaseApprovalSerializer(serializers.ModelSerializer):
    """审批信息序列化器"""
    approver_name = serializers.CharField(source='approver.username', read_only=True)
    approval_situation = serializers.CharField(source='result', read_only=True)

    class Meta:
        model = PurchaseApproval
        fields = ['approver_name', 'approve_time', 'approval_situation', 'comment']


class PurchasePaymentSerializer(serializers.ModelSerializer):
    """付款信息序列化器"""
    payer_name = serializers.CharField(source='payer.username', read_only=True)

    class Meta:
        model = PurchasePayment
        fields = ['payment_number', 'payment_amount', 'payment_time', 'payer_name']


# ============== 采购推荐助手序列化器 ============== #
class ConversationMessageSerializer(serializers.ModelSerializer):
    """聊天消息序列化器"""
    class Meta:
        model = ConversationMessage
        fields = ['message_id', 'role', 'content', 'created_at']
        read_only_fields = ['message_id', 'created_at']


class ConversationSessionSerializer(serializers.ModelSerializer):
    """聊天会话序列化器"""
    messages = ConversationMessageSerializer(many=True, read_only=True)
    
    class Meta:
        model = ConversationSession
        fields = ['session_id', 'user', 'created_at', 'updated_at', 'messages']
        read_only_fields = ['session_id', 'created_at', 'updated_at']


class ConversationCreateSerializer(serializers.Serializer):
    """创建会话序列化器"""
    user_id = serializers.IntegerField(required=False)


class MessageCreateSerializer(serializers.Serializer):
    """创建消息序列化器"""
    session_id = serializers.CharField()
    content = serializers.CharField()
    role = serializers.ChoiceField(choices=ConversationMessage.ROLE_CHOICES)


class QuerySerializer(serializers.Serializer):
    """用户查询序列化器"""
    session_id = serializers.CharField()
    query = serializers.CharField()

    model = PurchasePayment
    # fields = ['payment_number', 'payment_amount', 'payment_time', 'payer_name']


class PurchaseOrderDetailSerializer(serializers.ModelSerializer):
    """采购订单详情序列化器"""
    supplier_code = serializers.CharField(source='supplier.supplier_code', read_only=True)
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    supplier_address = serializers.CharField(source='supplier.address', read_only=True)
    supplier_contact = serializers.CharField(source='supplier.contact_person', read_only=True)
    buyer_name = serializers.CharField(source='buyer.username', read_only=True)

    # 关联数据
    items = PurchaseOrderItemSerializer(many=True, read_only=True)
    receipts = PurchaseReceiptSerializer(many=True, read_only=True)
    approvals = PurchaseApprovalSerializer(many=True, read_only=True)
    payments = PurchasePaymentSerializer(many=True, read_only=True)

    # 计算合计金额
    total_amount = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrder
        fields = [
            'order_number', 'supplier_code', 'supplier_name', 'supplier_address',
            'supplier_contact', 'status', 'buyer_name', 'warehouse', 'create_time',
            'expected_arrival_time', 'items', 'total_amount', 'receipts', 'approvals', 'payments'
        ]

    def get_total_amount(self, obj):
        return sum(item.subtotal for item in obj.items.all() if item.subtotal)


class PurchaseReturnItemSerializer(serializers.ModelSerializer):
    """采购退货商品明细序列化器"""
    product_code = serializers.CharField(write_only=True)
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    unit = serializers.CharField(source='product.unit', read_only=True)
    purchase_price = serializers.DecimalField(source='product.purchase_price', max_digits=10, decimal_places=2,
                                              read_only=True)

    class Meta:
        model = PurchaseReturnItem
        fields = ['product_code', 'product_name', 'unit', 'quantity', 'purchase_price', 'subtotal', 'return_reason']

    def create(self, validated_data):
        from .models import Product
        
        product_code = validated_data.pop('product_code')
        
        # 获取商品对象
        try:
            product = Product.objects.get(product_code=product_code)
        except Product.DoesNotExist:
            raise serializers.ValidationError({"product_code": "商品不存在"})
        
        validated_data['product'] = product
        return super().create(validated_data)


class PurchaseReturnLogisticsSerializer(serializers.ModelSerializer):
    """退货物流信息序列化器"""
    sender_name = serializers.CharField(source='sender.username', read_only=True)
    receiver_address = serializers.CharField(source='return_order.purchase_order.supplier.address', read_only=True)
    receiver_name = serializers.CharField(source='return_order.purchase_order.supplier.contact_person', read_only=True)

    class Meta:
        model = PurchaseReturnLogistics
        fields = ['tracking_number', 'logistics_company', 'receiver_address', 'receiver_name',
                  'send_address', 'sender_name', 'send_time', 'expected_delivery_time']


class PurchaseReturnApprovalSerializer(serializers.ModelSerializer):
    """退货审批信息序列化器"""
    approver_name = serializers.CharField(source='approver.username', read_only=True)
    approval_situation = serializers.CharField(source='result', read_only=True)

    class Meta:
        model = PurchaseReturnApproval
        fields = ['approver_name', 'approve_time', 'approval_situation', 'comment']


class PurchaseReturnRefundSerializer(serializers.ModelSerializer):
    """退款信息序列化器"""
    payee_name = serializers.CharField(source='payee.username', read_only=True)

    class Meta:
        model = PurchaseReturnRefund
        fields = ['refund_number', 'refund_amount', 'refund_time', 'payee_name']


class PurchaseReturnOrderDetailSerializer(serializers.ModelSerializer):
    """采购退单详情序列化器"""
    purchase_order_number = serializers.CharField(source='purchase_order.order_number', read_only=True)
    supplier_code = serializers.CharField(source='purchase_order.supplier.supplier_code', read_only=True)
    supplier_name = serializers.CharField(source='purchase_order.supplier.supplier_name', read_only=True)
    supplier_address = serializers.CharField(source='purchase_order.supplier.address', read_only=True)
    supplier_contact = serializers.CharField(source='purchase_order.supplier.contact_person', read_only=True)
    buyer_name = serializers.CharField(source='purchase_order.buyer.username', read_only=True)

    # 关联数据
    return_items = PurchaseReturnItemSerializer(many=True, read_only=True)
    logistics = PurchaseReturnLogisticsSerializer(many=True, read_only=True)
    approvals = PurchaseReturnApprovalSerializer(many=True, read_only=True)
    refunds = PurchaseReturnRefundSerializer(many=True, read_only=True)

    # 计算合计金额
    total_amount = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseReturnOrder
        fields = [
            'return_order_number', 'purchase_order_number', 'supplier_code', 'supplier_name',
            'supplier_address', 'supplier_contact', 'status', 'buyer_name', 'warehouse',
            'create_time', 'return_items', 'total_amount',
            'logistics', 'approvals', 'refunds'
        ]

    def get_total_amount(self, obj):
        return sum(item.subtotal for item in obj.return_items.all() if item.subtotal)


class SupplierSerializer(serializers.ModelSerializer):
    """供应商信息序列化器"""

    class Meta:
        model = Supplier
        fields = ['supplier_code', 'supplier_name', 'address', 'contact_person', 'contact_phone']


class ProductSerializer(serializers.ModelSerializer):
    """商品信息序列化器"""

    class Meta:
        model = Product
        fields = ['product_code', 'product_name', 'unit', 'purchase_price']


class PurchaseOrderForReturnSerializer(serializers.ModelSerializer):
    """用于退货的采购订单信息序列化器"""
    supplier_code = serializers.CharField(source='supplier.supplier_code', read_only=True)
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    items = PurchaseOrderItemSerializer(many=True, read_only=True)
    total_amount = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrder
        fields = ['order_number', 'supplier_code', 'supplier_name', 'warehouse', 'create_time', 'items', 'total_amount']

    def get_total_amount(self, obj):
        return sum(item.subtotal for item in obj.items.all() if item.subtotal)


class PurchaseOrderCreateSerializer(serializers.ModelSerializer):
    """采购订单创建序列化器"""
    items = PurchaseOrderItemSerializer(many=True)
    supplier_code = serializers.CharField(write_only=True)
    
    class Meta:
        model = PurchaseOrder
        fields = ['supplier_code', 'warehouse', 'expected_arrival_time', 'items']

    def create(self, validated_data):
        from django.utils import timezone
        from .models import Supplier
        
        items_data = validated_data.pop('items')
        supplier_code = validated_data.pop('supplier_code')
        
        # 自动生成订单号
        order_number = f"PO{timezone.now().strftime('%Y%m%d%H%M%S')}"
        
        # 获取供应商
        try:
            supplier = Supplier.objects.get(supplier_code=supplier_code)
        except Supplier.DoesNotExist:
            raise serializers.ValidationError({"supplier_code": "供应商不存在"})
        
        # 获取当前用户作为买家
        buyer = self.context['request'].user
        
        # 创建采购订单
        purchase_order = PurchaseOrder.objects.create(
            order_number=order_number,
            supplier=supplier,
            buyer=buyer,
            warehouse=validated_data['warehouse'],
            expected_arrival_time=validated_data['expected_arrival_time'],
            status='draft'
        )

        # 创建商品明细
        for item_data in items_data:
            item_serializer = PurchaseOrderItemSerializer(data=item_data, context=self.context)
            item_serializer.is_valid(raise_exception=True)
            item_serializer.save(purchase_order=purchase_order)

        return purchase_order


class PurchaseReturnOrderCreateSerializer(serializers.ModelSerializer):
    """采购退单创建序列化器"""
    return_items = PurchaseReturnItemSerializer(many=True)
    purchase_order_number = serializers.CharField(write_only=True)

    class Meta:
        model = PurchaseReturnOrder
        fields = ['purchase_order_number', 'warehouse', 'return_items']

    def create(self, validated_data):
        from django.utils import timezone
        from .models import PurchaseOrder
        
        return_items_data = validated_data.pop('return_items')
        purchase_order_number = validated_data.pop('purchase_order_number')
        
        # 获取采购订单
        try:
            purchase_order = PurchaseOrder.objects.get(order_number=purchase_order_number)
        except PurchaseOrder.DoesNotExist:
            raise serializers.ValidationError({"purchase_order_number": "采购订单不存在"})
        
        # 自动生成退单号
        return_order_number = f"PR{timezone.now().strftime('%Y%m%d%H%M%S')}"
        
        # 获取当前用户作为创建人
        created_by = self.context['request'].user
        
        # 创建采购退单
        purchase_return_order = PurchaseReturnOrder.objects.create(
            return_order_number=return_order_number,
            warehouse=validated_data['warehouse'],
            purchase_order=purchase_order,
            created_by=created_by,
            status='draft'
        )

        for item_data in return_items_data:
            item_serializer = PurchaseReturnItemSerializer(data=item_data, context=self.context)
            item_serializer.is_valid(raise_exception=True)
            item_serializer.save(return_order=purchase_return_order)

        return purchase_return_order