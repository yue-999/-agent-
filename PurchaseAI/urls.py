from django.urls import path
from .views import (
    PurchaseOrderListView, PurchaseReturnOrderListView,
    PurchaseOrderDetailView, PurchaseReturnOrderDetailView,
    supplier_list, product_list, purchase_order_for_return_list,
    purchase_order_detail_for_return, save_or_submit_purchase_order,
    save_or_submit_purchase_return_order, approve_purchase_order, approve_purchase_return_order, process_query,
    # 采购推荐助手API
    create_conversation, get_conversation_history, get_user_conversations, create_message,
    # 价格历史API
    product_price_history,
)

urlpatterns = [
    # 采购订单管理API
    path('purchase-orders/', PurchaseOrderListView.as_view(), name='purchase-order-list'),
    path('purchase-orders/<str:order_number>/', PurchaseOrderDetailView.as_view(), name='purchase-order-detail'),
    path('purchase-return-orders/', PurchaseReturnOrderListView.as_view(), name='purchase-return-order-list'),
    path('purchase-return-orders/<str:return_order_number>/', PurchaseReturnOrderDetailView.as_view(),
         name='purchase-return-order-detail'),
    path('suppliers/', supplier_list, name='supplier-list'),
    path('products/', product_list, name='product-list'),
    path('purchase-orders-for-return/', purchase_order_for_return_list, name='purchase-order-for-return-list'),
    path('purchase-orders-for-return/<str:order_number>/', purchase_order_detail_for_return,
         name='purchase-order-for-return-detail'),
    path('create-purchase-order/', save_or_submit_purchase_order, name='save-or-submit-purchase-order'),
    path('create-purchase-return-order/', save_or_submit_purchase_return_order,
         name='save-or-submit-purchase-return-order'),
    path('purchase-orders/<str:order_number>/approve/', approve_purchase_order, name='approve-purchase-order'),
    path('purchase-return-orders/<str:return_order_number>/approve/', approve_purchase_return_order,
         name='approve-purchase-return-order'),

    # 采购推荐助手API
    path('assistant/conversations/', create_conversation, name='create-conversation'),
    path('assistant/conversations/<str:session_id>/', get_conversation_history, name='get-conversation-history'),
    path('assistant/user-conversations/', get_user_conversations, name='get-user-conversations'),
    path('assistant/messages/', create_message, name='create-message'),
    path('assistant/query/', process_query, name='process-query'),
    
    # 价格历史API
    path('product-price-history/', product_price_history, name='product-price-history'),
]