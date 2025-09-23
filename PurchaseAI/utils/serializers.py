import datetime
import time

from rest_framework import serializers
from .models import (
    PurchaseOrder, Supplier, PurchaseReturnOrder, PurchaseOrderItem,
    PurchaseReceipt, PurchaseApproval, PurchasePayment, PurchaseReturnItem,
    PurchaseReturnLogistics, PurchaseReturnApproval, PurchaseReturnRefund, Product,
    ConversationSession, ConversationMessage
)
from .price_history_models import ProductPriceHistory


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
    id = serializers.CharField(source='product.product_code', read_only=True)
    product_code = serializers.CharField(write_only=True, required=False)
    product = serializers.IntegerField(write_only=True, required=False)
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    unit = serializers.CharField(source='product.unit', read_only=True)
    unit_price = serializers.DecimalField(source='product.purchase_price', max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = PurchaseOrderItem
        fields = ['id', 'product_code', 'product', 'product_name', 'unit', 'quantity', 'unit_price', 'subtotal']

    def validate(self, data):
        # 确保提供了product_code或product中的至少一个
        if not data.get('product_code') and not data.get('product'):
            raise serializers.ValidationError({"product_code": "product_code或product字段必须提供其中一个"})
        return data

    def create(self, validated_data):
        from .models import Product
        
        product = None
        
        # 优先使用product_code
        if 'product_code' in validated_data:
            product_code = validated_data.pop('product_code')
            try:
                product = Product.objects.get(product_code=product_code)
            except Product.DoesNotExist:
                raise serializers.ValidationError({"product_code": f"商品编码 {product_code} 不存在"})
        
        # 如果没有product_code但有product（商品ID）
        elif 'product' in validated_data:
            product_id = validated_data.pop('product')
            try:
                product = Product.objects.get(id=product_id)
            except Product.DoesNotExist:
                raise serializers.ValidationError({"product": f"商品ID {product_id} 不存在"})
        
        # 设置商品外键
        validated_data['product'] = product
        
        return super().create(validated_data)


class PurchaseReceiptSerializer(serializers.ModelSerializer):
    """收货信息序列化器"""
    receiver_name = serializers.CharField(source='receiver.username', read_only=True)
    receive_number = serializers.CharField(source='receipt_number', read_only=True)

    class Meta:
        model = PurchaseReceipt
        fields = ['tracking_number', 'logistics_company', 'receiver_name', 'receiver_phone', 'receive_time',
                  'received_quantity', 'receive_number']


class PurchaseApprovalSerializer(serializers.ModelSerializer):
    """审批信息序列化器"""
    approval_user_name = serializers.CharField(source='approver.username', read_only=True)
    approval_time = serializers.DateTimeField(source='approve_time', read_only=True)
    result = serializers.CharField(read_only=True)

    class Meta:
        model = PurchaseApproval
        fields = ['approval_user_name', 'approval_time', 'result', 'comment']


class PurchasePaymentSerializer(serializers.ModelSerializer):
    """付款信息序列化器"""

    payer = serializers.CharField(source='payer.username', read_only=True)

    class Meta:
        model = PurchasePayment
        fields = ['payment_number', 'payment_amount', 'payment_time', 'payer']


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
    """查询请求序列化器"""
    query = serializers.CharField(required=True, help_text="查询内容")
    session_id = serializers.CharField(required=False, help_text="会话ID")


class PriceTrendSerializer(serializers.Serializer):
    """价格趋势数据序列化器"""
    date = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    avg_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    low_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    high_price = serializers.DecimalField(max_digits=10, decimal_places=2)


class ProductPriceSummarySerializer(serializers.Serializer):
    """商品价格汇总数据序列化器"""
    product_name = serializers.CharField()
    last_update_time = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    current_avg_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    price_change_from_yesterday = serializers.DecimalField(max_digits=10, decimal_places=2)
    max_price_30days = serializers.DecimalField(max_digits=10, decimal_places=2)
    max_price_date_30days = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    min_price_30days = serializers.DecimalField(max_digits=10, decimal_places=2)
    min_price_date_30days = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    weekly_trend = PriceTrendSerializer(many=True)
    monthly_trend = PriceTrendSerializer(many=True)
    
    # 新增的价格分析字段
    price_performance = serializers.DictField(required=False)
    price_comparison = serializers.ListField(required=False, child=serializers.DictField())
    price_extremes = serializers.DictField(required=False)
    price_volatility = serializers.DictField(required=False)
    price_distribution = serializers.ListField(required=False, child=serializers.DictField())
    price_unit = serializers.CharField(allow_null=True, required=False)  # 添加价格单位字段
    news_analysis = serializers.DictField(required=False, allow_null=True)  # 添加新闻分析字段
    
    # 新增的价格分析字段
    price_performance = serializers.DictField(required=False)
    price_comparison = serializers.ListField(required=False, child=serializers.DictField())
    price_extremes = serializers.DictField(required=False)
    price_volatility = serializers.DictField(required=False)
    price_distribution = serializers.ListField(required=False, child=serializers.DictField())


class PurchaseOrderDetailSerializer(serializers.ModelSerializer):
    """采购订单详情序列化器"""
    supplier_code = serializers.CharField(source='supplier.supplier_code', read_only=True)
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    supplier_address = serializers.CharField(source='supplier.address', read_only=True)
    supplier_contact = serializers.CharField(source='supplier.contact_person', read_only=True)
    contact_phone = serializers.CharField(source='supplier.contact_phone', read_only=True)
    buyer_name = serializers.CharField(source='buyer.username', read_only=True)

    # 关联数据
    items = PurchaseOrderItemSerializer(many=True, read_only=True)
    receive_info = PurchaseReceiptSerializer(many=True, read_only=True, source='receipts')
    approval_info = PurchaseApprovalSerializer(read_only=True, source='approvals.first')
    pay_info = PurchasePaymentSerializer(read_only=True, source='payments.first')

    # 计算合计金额
    total_amount = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrder
        fields = [
            'order_number', 'supplier_code', 'supplier_name', 'supplier_address',
            'supplier_contact', 'contact_phone', 'status', 'buyer_name', 'warehouse', 'create_time',
            'expected_arrival_time', 'items', 'total_amount', 'receive_info', 'approval_info', 'pay_info'
        ]

    def get_total_amount(self, obj):
        return sum(item.subtotal for item in obj.items.all() if item.subtotal)


class PurchaseReturnItemSerializer(serializers.ModelSerializer):
    """采购退货商品明细序列化器"""
    id = serializers.CharField(source='product.product_code', read_only=True)
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    unit = serializers.CharField(source='product.unit', read_only=True)
    return_quantity = serializers.CharField(source='quantity', write_only=True, required=False)
    unit_price = serializers.DecimalField(source='product.purchase_price', max_digits=10, decimal_places=2, read_only=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    return_reason = serializers.CharField()
    product_id = serializers.IntegerField(write_only=True)

    class Meta:
        model = PurchaseReturnItem
        fields = ['id', 'product_name', 'unit', 'return_quantity', 'unit_price', 'subtotal', 'return_reason', 'product_id']

    def create(self, validated_data):
        from .models import Product
        # 从validated_data中获取product_id并查询Product对象
        product_id = validated_data.pop('product_id')
        try:
            product = Product.objects.get(id=product_id)
        except Product.DoesNotExist:
            raise serializers.ValidationError({"product_id": "商品不存在"})

        quantity = validated_data.get('quantity', None)
        
        if quantity is None and 'quantity' in self.initial_data:
            quantity = self.initial_data['quantity']
            
        if quantity is None or quantity == "":
            raise serializers.ValidationError({"quantity": "退货数量不能为空"})

        # 将字符串格式的quantity转换为整数
        try:
            quantity = int(quantity)
        except (ValueError, TypeError):
            raise serializers.ValidationError({"quantity": "退货数量必须是有效的数字"})

        # 获取return_order参数
        return_order = self.context.get('return_order')
        if not return_order:
            raise serializers.ValidationError({"return_order": "退货订单不能为空"})

        # 从validated_data中移除quantity（如果存在）
        validated_data.pop('quantity', None)

        # 创建PurchaseReturnItem记录
        return PurchaseReturnItem.objects.create(
            product=product,
            quantity=quantity,
            return_order=return_order,
            **validated_data
        )


class PurchaseReturnLogisticsSerializer(serializers.ModelSerializer):
    """退货物流信息序列化器"""
    return_tracking_number = serializers.CharField(source='tracking_number', read_only=True)
    logistics_company = serializers.CharField(read_only=True)
    sender_name = serializers.CharField(source='sender.username', read_only=True)
    send_address = serializers.CharField(read_only=True)
    send_time = serializers.DateTimeField(read_only=True)
    expected_arrival_time = serializers.DateTimeField(source='expected_delivery_time', read_only=True)
    receiver_name = serializers.CharField(source='return_order.purchase_order.supplier.contact_person', read_only=True)
    receiver_phone = serializers.CharField(read_only=True)

    class Meta:
        model = PurchaseReturnLogistics
        fields = ['return_tracking_number', 'logistics_company', 'sender_name', 'send_address',
                  'send_time', 'expected_arrival_time', 'receiver_name', 'receiver_phone']


class PurchaseReturnApprovalSerializer(serializers.ModelSerializer):
    """退货审批信息序列化器"""
    approval_user_name = serializers.CharField(source='approver.username', read_only=True)
    approval_time = serializers.DateTimeField(source='approve_time', read_only=True)
    result = serializers.CharField(read_only=True)
    comment = serializers.CharField(read_only=True)

    class Meta:
        model = PurchaseReturnApproval
        fields = ['approval_user_name', 'approval_time', 'result', 'comment']


class PurchaseReturnRefundSerializer(serializers.ModelSerializer):
    """退款信息序列化器"""
    refund_number = serializers.CharField(read_only=True)
    refund_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    refund_time = serializers.DateTimeField(read_only=True)
    refund_receiver = serializers.CharField(source='payee', read_only=True)

    class Meta:
        model = PurchaseReturnRefund
        fields = ['refund_number', 'refund_amount', 'refund_time', 'refund_receiver']


class PurchaseReturnOrderDetailSerializer(serializers.ModelSerializer):
    """采购退单详情序列化器"""
    source_order_number = serializers.CharField(source='purchase_order.order_number', read_only=True)
    supplier_code = serializers.CharField(source='purchase_order.supplier.supplier_code', read_only=True)
    supplier_name = serializers.CharField(source='purchase_order.supplier.supplier_name', read_only=True)
    supplier_address = serializers.CharField(source='purchase_order.supplier.address', read_only=True)
    supplier_contact = serializers.CharField(source='purchase_order.supplier.contact_person', read_only=True)
    contact_phone = serializers.CharField(source='purchase_order.supplier.contact_phone', read_only=True)
    buyer_name = serializers.CharField(source='purchase_order.buyer.username', read_only=True)
    expected_return_time = serializers.DateTimeField(read_only=True)

    # 关联数据
    return_items = PurchaseReturnItemSerializer(many=True, read_only=True)
    logistics_info = PurchaseReturnLogisticsSerializer(many=True, read_only=True, source='logistics')
    approval_info = PurchaseReturnApprovalSerializer(many=True, read_only=True, source='approvals')
    refund_info = PurchaseReturnRefundSerializer(many=True, read_only=True, source='refunds')

    # 计算合计金额
    total_return_amount = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseReturnOrder
        fields = [
            'return_order_number', 'source_order_number', 'supplier_code', 'supplier_name',
            'supplier_address', 'supplier_contact', 'contact_phone', 'status', 'buyer_name', 'warehouse',
            'create_time', 'expected_return_time', 'return_items', 'total_return_amount',
            'logistics_info', 'approval_info', 'refund_info'
        ]

    def get_total_return_amount(self, obj):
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
    supplier_address = serializers.CharField(source='supplier.address', read_only=True)
    supplier_contact = serializers.CharField(source='supplier.contact_person', read_only=True)
    contact_phone = serializers.CharField(source='supplier.contact_phone', read_only=True)
    items = PurchaseOrderItemSerializer(many=True, read_only=True)
    total_amount = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrder
        fields = ['order_number', 'supplier_code', 'supplier_name', 'supplier_address', 'supplier_contact', 'contact_phone', 'warehouse', 'create_time', 'items', 'total_amount']

    def get_total_amount(self, obj):
        return sum(item.subtotal for item in obj.items.all() if item.subtotal)


class PurchaseOrderCreateSerializer(serializers.ModelSerializer):
    """采购订单创建序列化器"""
    items = PurchaseOrderItemSerializer(many=True)
    supplier_code = serializers.CharField(write_only=True)
    supplier_name = serializers.CharField(write_only=True, required=False)
    supplier_address = serializers.CharField(write_only=True, required=False)
    contact_person = serializers.CharField(write_only=True, required=False)
    contact_phone = serializers.CharField(write_only=True, required=False)
    order_number = serializers.CharField(required=False)
    create_time = serializers.DateTimeField(required=False)
    buyer_id = serializers.IntegerField(write_only=True, required=False)
    status = serializers.CharField(required=False)
    
    class Meta:
        model = PurchaseOrder
        fields = [
            'order_number', 'supplier_code', 'supplier_name', 'supplier_address',
            'contact_person', 'contact_phone', 'warehouse', 'status', 'buyer_id',
            'create_time', 'expected_arrival_time', 'items'
        ]

    def create(self, validated_data):
        from django.db import transaction
        from .models import Supplier, Product
        from user.index.pojo.userModels import CustomUser
        
        with transaction.atomic():
            items_data = validated_data.pop('items')
            supplier_code = validated_data.pop('supplier_code')
            supplier_name = validated_data.pop('supplier_name', None)
            supplier_address = validated_data.pop('supplier_address', None)
            contact_person = validated_data.pop('contact_person', None)
            contact_phone = validated_data.pop('contact_phone', None)
            order_number = validated_data.pop('order_number', None)
            create_time = validated_data.pop('create_time', None)
            create_by = validated_data.pop('create_by', None)
            status = validated_data.pop('status', 'draft')

            # 获取或创建供应商
            try:
                supplier = Supplier.objects.get(supplier_code=supplier_code)
                # 更新供应商信息（如果提供了新的信息）
                if supplier_name:
                    supplier.supplier_name = supplier_name
                if supplier_address:
                    supplier.address = supplier_address
                if contact_person:
                    supplier.contact_person = contact_person
                if contact_phone:
                    supplier.contact_phone = contact_phone
                supplier.save()
            except Supplier.DoesNotExist:
                # 创建新供应商
                supplier = Supplier.objects.create(
                    supplier_code=supplier_code,
                    supplier_name=supplier_name or f"供应商_{supplier_code}",
                    address=supplier_address,
                    contact_person=contact_person,
                    contact_phone=contact_phone
                )

            # 获取买家（下单人）
            if create_by:
                try:
                    buyer = CustomUser.objects.get(id=create_by)
                except CustomUser.DoesNotExist:
                    buyer = self.context['request'].user
            else:
                buyer = self.context['request'].user

            # 生成订单号（如果未提供）
            if not order_number:
                order_number = f"PO{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"

            # 创建采购订单
            purchase_order = PurchaseOrder.objects.create(
                order_number=order_number,
                supplier=supplier,
                buyer=buyer,
                warehouse=validated_data['warehouse'],
                expected_arrival_time=validated_data['expected_arrival_time'],
                status=status,
                create_time=create_time or datetime.datetime.now()
            )

            # 创建商品明细
            for item_data in items_data:
                item_serializer = PurchaseOrderItemSerializer(data=item_data, context=self.context)
                item_serializer.is_valid(raise_exception=True)
                item_serializer.save(purchase_order=purchase_order)

            return purchase_order

    def update(self, instance, validated_data):
        from django.db import transaction
        from .models import Supplier, Product
        from user.index.pojo.userModels import CustomUser

        with transaction.atomic():
            items_data = validated_data.pop('items')
            supplier_code = validated_data.pop('supplier_code')
            supplier_name = validated_data.pop('supplier_name', None)
            supplier_address = validated_data.pop('supplier_address', None)
            contact_person = validated_data.pop('contact_person', None)
            contact_phone = validated_data.pop('contact_phone', None)
            create_by = validated_data.pop('create_by', None)
            status = validated_data.pop('status', instance.status)

            # 获取或创建供应商
            try:
                supplier = Supplier.objects.get(supplier_code=supplier_code)
                # 更新供应商信息（如果提供了新的信息）
                if supplier_name:
                    supplier.supplier_name = supplier_name
                if supplier_address:
                    supplier.address = supplier_address
                if contact_person:
                    supplier.contact_person = contact_person
                if contact_phone:
                    supplier.contact_phone = contact_phone
                supplier.save()
            except Supplier.DoesNotExist:
                # 创建新供应商
                supplier = Supplier.objects.create(
                    supplier_code=supplier_code,
                    supplier_name=supplier_name or f"供应商_{supplier_code}",
                    address=supplier_address,
                    contact_person=contact_person,
                    contact_phone=contact_phone
                )

            # 获取买家（下单人）
            if create_by:
                try:
                    buyer = CustomUser.objects.get(id=create_by)
                except CustomUser.DoesNotExist:
                    buyer = self.context['request'].user
            else:
                buyer = instance.buyer
            
            # 更新采购订单
            instance.supplier = supplier
            instance.buyer = buyer
            instance.warehouse = validated_data['warehouse']
            instance.expected_arrival_time = validated_data['expected_arrival_time']
            instance.status = status
            instance.save()

            # 删除旧的商品明细
            instance.items.all().delete()
            
            # 创建新的商品明细
            for item_data in items_data:
                item_serializer = PurchaseOrderItemSerializer(data=item_data, context=self.context)
                item_serializer.is_valid(raise_exception=True)
                item_serializer.save(purchase_order=instance)

            return instance


class PurchaseReturnOrderCreateSerializer(serializers.ModelSerializer):
    """采购退单创建序列化器"""
    return_items = PurchaseReturnItemSerializer(many=True)
    purchase_order_number = serializers.CharField(write_only=True, required=False)
    order_number = serializers.CharField(write_only=True, required=False, help_text="兼容旧版本字段名")
    supplier_code = serializers.CharField(write_only=True)
    supplier_name = serializers.CharField(write_only=True, required=False)
    supplier_address = serializers.CharField(write_only=True, required=False)
    contact_person = serializers.CharField(write_only=True, required=False)
    contact_phone = serializers.CharField(write_only=True, required=False)
    create_time = serializers.DateTimeField(required=False)
    created_by = serializers.IntegerField(write_only=True, required=False)
    create_by = serializers.IntegerField(write_only=True, required=False, help_text="兼容旧版本字段名")
    status = serializers.CharField(required=False)
    return_amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)
    total_amount = serializers.DecimalField(max_digits=10, decimal_places=2, write_only=True, required=False, help_text="兼容旧版本字段名")
    return_order_number = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = PurchaseReturnOrder
        fields = [
            'return_order_number', 'order_number', 'purchase_order_number', 'supplier_code', 'supplier_name', 
            'supplier_address', 'contact_person', 'contact_phone', 'warehouse', 
            'status', 'created_by', 'create_by', 'create_time', 'return_items', 'return_amount', 'total_amount'
        ]

    def create(self, validated_data):
        from django.db import transaction
        from .models import PurchaseOrder, Supplier
        from user.index.pojo.userModels import CustomUser
        
        with transaction.atomic():
            return_items_data = validated_data.pop('return_items')
            purchase_order_number = validated_data.pop('purchase_order_number', None) or validated_data.pop('order_number', None)
            supplier_code = validated_data.pop('supplier_code')
            supplier_name = validated_data.pop('supplier_name', None)
            supplier_address = validated_data.pop('supplier_address', None)
            contact_person = validated_data.pop('contact_person', None)
            contact_phone = validated_data.pop('contact_phone', None)
            return_order_number = validated_data.pop('return_order_number', None)
            create_time = validated_data.pop('create_time', None)
            created_by = validated_data.pop('created_by', None) or validated_data.pop('create_by', None)
            status = validated_data.pop('status', 'draft')
            return_amount = validated_data.pop('return_amount', None) or validated_data.pop('total_amount', None)
            validated_data['return_amount'] = return_amount
            
            # 获取采购订单
            try:
                purchase_order = PurchaseOrder.objects.get(order_number=purchase_order_number)
            except PurchaseOrder.DoesNotExist:
                raise serializers.ValidationError({"purchase_order_number": "采购订单不存在"})
            
            # 获取或创建供应商
            try:
                supplier = Supplier.objects.get(supplier_code=supplier_code)
                # 更新供应商信息（如果提供了新的信息）
                if supplier_name:
                    supplier.supplier_name = supplier_name
                if supplier_address:
                    supplier.address = supplier_address
                if contact_person:
                    supplier.contact_person = contact_person
                if contact_phone:
                    supplier.contact_phone = contact_phone
                supplier.save()
            except Supplier.DoesNotExist:
                # 创建新供应商
                supplier = Supplier.objects.create(
                    supplier_code=supplier_code,
                    supplier_name=supplier_name or '未知供应商',
                    address=supplier_address or '',
                    contact_person=contact_person or '',
                    contact_phone=contact_phone or ''
                )
            
            # 生成退货单号（如果未提供）
            if not return_order_number:
                return_order_number = f"RT{time.strftime('%Y%m%d%H%M%S')}"
            
            # 创建退货单
            return_order_data = {
                'return_order_number': return_order_number,
                'purchase_order': purchase_order,
                'warehouse': validated_data.get('warehouse', ''),
                'status': status,
                'expected_return_time': validated_data.get('expected_return_time'),
                'return_amount': validated_data.get('return_amount', 0),
            }
            
            if created_by:
                try:
                    created_by_user = CustomUser.objects.get(id=created_by)
                    return_order_data['created_by'] = created_by_user
                except CustomUser.DoesNotExist:
                    raise serializers.ValidationError({"created_by": "创建人不存在"})
            
            if create_time:
                return_order_data['create_time'] = create_time
            
            return_order = PurchaseReturnOrder.objects.create(**return_order_data)
            
            # 创建退货商品明细
            total_amount = 0
            for item_data in return_items_data:
                from .models import Product
                # 从item_data中获取product_id并查询Product对象
                product_id = item_data.pop('product_id')
                try:
                    product = Product.objects.get(id=product_id)
                except Product.DoesNotExist:
                    raise serializers.ValidationError(f"商品ID {product_id} 不存在")
                
                quantity = item_data.get('quantity', 0) or item_data.get('return_quantity', 0)
                # 确保quantity是Decimal类型
                try:
                    from decimal import Decimal, ConversionSyntax
                    quantity = Decimal(str(quantity))
                except (ValueError, TypeError, ConversionSyntax):
                    from decimal import Decimal
                    quantity = Decimal('0')
                subtotal = product.purchase_price * quantity
                total_amount += subtotal
                
                PurchaseReturnItem.objects.create(
                    return_order=return_order,
                    product=product,
                    quantity=quantity,
                    return_reason=item_data.get('return_reason', '质量不达标'),
                    subtotal=subtotal
                )
            
            # 更新退货总金额
            return_order.return_amount = total_amount
            return_order.save()
            
            return return_order
    
    def update(self, instance, validated_data):
        from django.db import transaction
        from .models import PurchaseOrder, Supplier
        from user.index.pojo.userModels import CustomUser
        # print(instance)
        # print(validated_data)
        with transaction.atomic():
            return_items_data = validated_data.pop('return_items')
            purchase_order_number = validated_data.pop('purchase_order_number', None) or validated_data.pop('order_number', None)
            supplier_code = validated_data.pop('supplier_code')
            supplier_name = validated_data.pop('supplier_name', None)
            supplier_address = validated_data.pop('supplier_address', None)
            contact_person = validated_data.pop('contact_person', None)
            contact_phone = validated_data.pop('contact_phone', None)
            created_by = validated_data.pop('created_by', None) or validated_data.pop('create_by', None)
            status = validated_data.pop('status', instance.status)
            # 处理总金额字段
            if 'total_amount' in validated_data:
                validated_data['return_amount'] = validated_data.pop('total_amount')
            print(return_items_data)
            # 获取采购订单
            try:
                purchase_order = PurchaseOrder.objects.get(order_number=purchase_order_number)
            except PurchaseOrder.DoesNotExist:
                raise serializers.ValidationError({"purchase_order_number": "采购订单不存在"})
            
            # 获取或创建供应商
            try:
                supplier = Supplier.objects.get(supplier_code=supplier_code)
                # 更新供应商信息（如果提供了新的信息）
                if supplier_name:
                    supplier.supplier_name = supplier_name
                if supplier_address:
                    supplier.address = supplier_address
                if contact_person:
                    supplier.contact_person = contact_person
                if contact_phone:
                    supplier.contact_phone = contact_phone
                supplier.save()
            except Supplier.DoesNotExist:
                # 创建新供应商
                supplier = Supplier.objects.create(
                    supplier_code=supplier_code,
                    supplier_name=supplier_name or '未知供应商',
                    address=supplier_address or '',
                    contact_person=contact_person or '',
                    contact_phone=contact_phone or ''
                )
            
            # 获取创建人
            if created_by:
                try:
                    created_by_user = CustomUser.objects.get(id=created_by)
                except CustomUser.DoesNotExist:
                    created_by_user = self.context['request'].user
            else:
                created_by_user = self.context['request'].user
            
            # 更新退货单信息
            instance.purchase_order = purchase_order
            instance.warehouse = validated_data.get('warehouse', instance.warehouse)
            instance.status = status
            instance.created_by = created_by_user
            if validated_data.get('create_time'):
                instance.create_time = validated_data['create_time']
            if validated_data.get('return_amount'):
                instance.return_amount = validated_data['return_amount']
            instance.save()
            
            # 删除旧的退货商品明细
            instance.return_items.all().delete()
            
            # 创建新的退货商品明细
            total_amount = 0
            for item_data in return_items_data:
                from .models import Product
                # 从item_data中获取product_id并查询Product对象
                product_id = item_data.get('product_id')
                try:
                    product = Product.objects.get(id=product_id)
                except Product.DoesNotExist:
                    raise serializers.ValidationError(f"商品ID {product_id} 不存在")

                quantity = item_data.get('quantity', 0)
                # 确保quantity是有效的数字
                try:
                    from decimal import Decimal, ConversionSyntax
                    quantity = Decimal(str(quantity))
                except (ValueError, TypeError, ConversionSyntax):
                    from decimal import Decimal
                    quantity = Decimal('0')

                subtotal = product.purchase_price * quantity
                total_amount += subtotal
                
                PurchaseReturnItem.objects.create(
                    return_order=instance,
                    product=product,
                    quantity=quantity,
                    return_reason=item_data.get('return_reason',"质量不达标"),
                    subtotal=subtotal
                )
            
            # 更新退货总金额
            instance.return_amount = total_amount
            instance.save()
            
            return instance


class PriceTrendSerializer(serializers.Serializer):
    """价格趋势数据序列化器"""
    date = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    avg_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    low_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    high_price = serializers.DecimalField(max_digits=10, decimal_places=2)


class ProductPriceSummarySerializer(serializers.Serializer):
    """商品价格汇总数据序列化器"""
    product_name = serializers.CharField()
    last_update_time = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    current_avg_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    price_change_from_yesterday = serializers.DecimalField(max_digits=10, decimal_places=2)
    max_price_30days = serializers.DecimalField(max_digits=10, decimal_places=2)
    max_price_date_30days = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    min_price_30days = serializers.DecimalField(max_digits=10, decimal_places=2)
    min_price_date_30days = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    weekly_trend = PriceTrendSerializer(many=True)
    monthly_trend = PriceTrendSerializer(many=True)