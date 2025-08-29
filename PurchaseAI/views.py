from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from .models import PurchaseOrder, PurchaseReturnOrder, Supplier, Product
from .serializers import (
    PurchaseOrderListSerializer, PurchaseReturnOrderListSerializer,
    PurchaseOrderDetailSerializer, PurchaseReturnOrderDetailSerializer,
    SupplierSerializer, ProductSerializer, PurchaseOrderForReturnSerializer,
    PurchaseOrderCreateSerializer, PurchaseReturnOrderCreateSerializer
)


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