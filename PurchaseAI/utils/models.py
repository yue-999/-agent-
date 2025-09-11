from django.db import models
from django.utils import timezone
import uuid

from user.index.pojo.userModels import CustomUser


# ============== 基础信息表 ============== #
class Supplier(models.Model):
    """供应商信息表"""
    supplier_code = models.CharField(max_length=50, verbose_name="供应商编号", unique=True)
    supplier_name = models.CharField(max_length=100, verbose_name="供应商名称")
    address = models.CharField(max_length=255, verbose_name="供应商地址", null=True, blank=True)
    contact_person = models.CharField(max_length=50, verbose_name="联系人", null=True, blank=True)
    contact_phone = models.CharField(max_length=20, verbose_name="联系电话", null=True, blank=True)

    class Meta:
        verbose_name = "供应商信息"
        verbose_name_plural = verbose_name
        db_table = "suppliers"

    def __str__(self):
        return self.supplier_name


class Product(models.Model):
    """商品信息表"""
    product_code = models.CharField(max_length=50, verbose_name="商品编码", unique=True)
    product_name = models.CharField(max_length=100, verbose_name="商品名称")
    unit = models.CharField(max_length=20, verbose_name="商品单位", default="件")  # 如“件”“个”
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="采购单价")

    class Meta:
        verbose_name = "商品信息"
        verbose_name_plural = verbose_name
        db_table = "products"

    def __str__(self):
        return self.product_name


# ============== 采购订单主流程 ============== #
class PurchaseOrder(models.Model):
    """采购订单表"""
    ORDER_STATUS_CHOICES = (
        ("draft", "草稿"),
        ("pending", "待审核"),
        ("approved", "已审核"),
        ("shipped", "待发货"),
        ("received", "待收货"),
        ("completed", "已完成"),
        ("cancelled", "已取消"),
        ("rejected", "审核未通过"),
    )
    order_number = models.CharField(max_length=50, verbose_name="采购订单号", unique=True)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, verbose_name="供应商")
    buyer = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="下单人", related_name="purchase_orders")  # 修改为ForeignKey
    warehouse = models.CharField(max_length=50, verbose_name="收货仓库")
    create_time = models.DateTimeField(default=timezone.now, verbose_name="订单创建时间")
    expected_arrival_time = models.DateTimeField(verbose_name="预期到货时间")
    status = models.CharField(max_length=20, choices=ORDER_STATUS_CHOICES, default="draft", verbose_name="单据状态")

    class Meta:
        verbose_name = "采购订单"
        verbose_name_plural = verbose_name
        db_table = "purchase_orders"

    def __str__(self):
        return self.order_number


class PurchaseOrderItem(models.Model):
    """采购订单商品明细"""
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, verbose_name="关联采购订单", related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="商品")
    quantity = models.IntegerField(verbose_name="采购数量")
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="小计", blank=True, null=True)

    # 自动计算小计（可选：也可通过信号或业务逻辑处理）
    def save(self, *args, **kwargs):
        self.subtotal = self.quantity * self.product.purchase_price
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = "采购订单商品明细"
        verbose_name_plural = verbose_name
        db_table = "purchase_order_item"

    def __str__(self):
        return f"{self.purchase_order.order_number} - {self.product.product_name}"


class PurchaseReceipt(models.Model):
    """收货信息表（采购订单收货）"""
    receipt_number = models.CharField(max_length=50, verbose_name="入库单号", unique=True)
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, verbose_name="关联采购订单")
    logistics_company = models.CharField(max_length=100, verbose_name="物流公司")
    receiver = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="收货人", related_name="purchase_receipts")
    receiver_phone = models.CharField(max_length=20, verbose_name="收货人手机号")
    receive_time = models.DateTimeField(verbose_name="收货时间")
    received_quantity = models.IntegerField(verbose_name="收货数量")
    
    class Meta:
        verbose_name = "采购收货信息"
        verbose_name_plural = verbose_name
        db_table = "purchase_receipt"

    def __str__(self):
        return self.receipt_number


# ============== 采购推荐助手 ============== #
class ConversationSession(models.Model):
    """聊天会话表"""
    session_id = models.CharField(max_length=50, primary_key=True, default=uuid.uuid4, editable=False, verbose_name="会话ID")
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, verbose_name="用户", related_name="conversation_sessions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        verbose_name = "聊天会话"
        verbose_name_plural = verbose_name
        db_table = "conversation_session"

    def __str__(self):
        return f"会话 {self.session_id}"


class ConversationMessage(models.Model):
    """聊天消息表"""
    ROLE_CHOICES = (
        ("user", "用户"),
        ("assistant", "助手"),
    )
    message_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, verbose_name="消息ID")
    session = models.ForeignKey(ConversationSession, on_delete=models.CASCADE, verbose_name="关联会话", related_name="messages")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, verbose_name="消息角色")
    content = models.TextField(verbose_name="消息内容")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")

    class Meta:
        verbose_name = "聊天消息"
        verbose_name_plural = verbose_name
        db_table = "conversation_message"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role}: {self.content[:20]}..."
        verbose_name_plural = verbose_name
        db_table = "purchase_receipt"

    def __str__(self):
        return self.receipt_number


class PurchaseApproval(models.Model):
    """采购订单审批信息"""
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, verbose_name="关联采购订单")
    approver = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="审批人", related_name="purchase_approvals")
    approve_time = models.DateTimeField(default=timezone.now, verbose_name="审批时间")
    result = models.CharField(max_length=20, verbose_name="审批结果", choices=(("approved", "通过"), ("rejected", "驳回")))
    comment = models.TextField(verbose_name="审批意见", null=True, blank=True)

    class Meta:
        verbose_name = "采购订单审批"
        verbose_name_plural = verbose_name
        db_table = "purchase_approval"

    def __str__(self):
        return f"{self.purchase_order.order_number} - {self.approver}"


class PurchasePayment(models.Model):
    """采购付款信息"""
    payment_number = models.CharField(max_length=50, verbose_name="付款单号", unique=True)
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, verbose_name="关联采购订单")
    payment_amount = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="付款金额")
    payment_time = models.DateTimeField(default=timezone.now, verbose_name="付款时间")
    payer = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="付款人", related_name="purchase_payments")

    class Meta:
        verbose_name = "采购付款"
        verbose_name_plural = verbose_name
        db_table = "purchase_payment"

    def __str__(self):
        return self.payment_number


# ============== 采购退货主流程 ============== #
class PurchaseReturnOrder(models.Model):
    """采购退货单"""
    RETURN_STATUS_CHOICES = (
        ("draft", "草稿"),
        ("pending", "待审核"),
        ("shipped", "待出库"),
        ("completed", "已完成"),
        ("cancelled", "已取消"),
        ("rejected", "审核未通过"),
    )
    return_order_number = models.CharField(max_length=50, verbose_name="采购退货单号", unique=True)
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, verbose_name="关联采购订单")
    warehouse = models.CharField(max_length=50, verbose_name="退货仓库")
    create_time = models.DateTimeField(default=timezone.now, verbose_name="创建时间")
    expected_return_time = models.DateTimeField(verbose_name="预计退货时间", null=True, blank=True)
    created_by = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="创建人", related_name="purchase_return_orders")
    status = models.CharField(max_length=20, choices=RETURN_STATUS_CHOICES, default="draft", verbose_name="单据状态")
    return_amount = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="退货金额", blank=True, null=True)

    # 自动计算退货金额（可选：关联商品明细后计算）
    class Meta:
        verbose_name = "采购退货单"
        verbose_name_plural = verbose_name
        db_table = "purchase_return_orders"

    def __str__(self):
        return self.return_order_number


class PurchaseReturnItem(models.Model):
    """采购退货商品明细"""
    return_order = models.ForeignKey(PurchaseReturnOrder, on_delete=models.CASCADE, verbose_name="关联退货单", related_name="return_items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="商品")
    quantity = models.IntegerField(verbose_name="退货数量")
    return_reason = models.CharField(max_length=255, verbose_name="退款原因", default="质量不达标")  # 可扩展枚举
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="小计", blank=True, null=True)

    # 自动计算小计
    def save(self, *args, **kwargs):
        self.subtotal = self.quantity * self.product.purchase_price
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = "采购退货商品明细"
        verbose_name_plural = verbose_name
        db_table = "purchase_return_item"

    def __str__(self):
        return f"{self.return_order.return_order_number} - {self.product.product_name}"


class PurchaseReturnLogistics(models.Model):
    """退货物流信息"""
    return_order = models.ForeignKey(PurchaseReturnOrder, on_delete=models.CASCADE, verbose_name="关联退货单")
    logistics_company = models.CharField(max_length=100, verbose_name="物流公司")
    tracking_number = models.CharField(max_length=50, verbose_name="出库单号", unique=True)
    sender = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="发货人", related_name="purchase_return_logistics")
    send_address = models.CharField(max_length=255, verbose_name="发货地址")
    send_time = models.DateTimeField(verbose_name="发货时间")
    expected_delivery_time = models.DateTimeField(verbose_name="预计送达时间")

    class Meta:
        verbose_name = "退货物流信息"
        verbose_name_plural = verbose_name
        db_table = "purchase_return_logistics"

    def __str__(self):
        return self.tracking_number


class PurchaseReturnApproval(models.Model):
    """退货审批信息"""
    return_order = models.ForeignKey(PurchaseReturnOrder, on_delete=models.CASCADE, verbose_name="关联退货单")
    approver = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="审批人", related_name="purchase_return_approvals")
    approve_time = models.DateTimeField(default=timezone.now, verbose_name="审批时间")
    result = models.CharField(max_length=20, verbose_name="审批结果", choices=(("approved", "通过"), ("rejected", "驳回")))
    comment = models.TextField(verbose_name="审批意见", null=True, blank=True)

    class Meta:
        verbose_name = "退货审批"
        verbose_name_plural = verbose_name
        db_table = "purchase_return_approval"

    def __str__(self):
        return f"{self.return_order.return_order_number} - {self.approver}"


class PurchaseReturnRefund(models.Model):
    """退货退款信息"""
    refund_number = models.CharField(max_length=50, verbose_name="退款单号", unique=True)
    return_order = models.ForeignKey(PurchaseReturnOrder, on_delete=models.CASCADE, verbose_name="关联退货单")
    refund_amount = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="退款金额")
    refund_time = models.DateTimeField(default=timezone.now, verbose_name="退款时间")
    payee = models.ForeignKey(CustomUser, on_delete=models.PROTECT, verbose_name="退款收款人", related_name="purchase_return_refunds")

    class Meta:
        verbose_name = "退货退款"
        verbose_name_plural = verbose_name
        db_table = "purchase_return_refund"

    def __str__(self):
        return self.refund_number