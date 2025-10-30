from django.urls import path
from .views import (
    SearchView, AsyncSearchView, AsyncSearchBatchView, AsyncSearchStatusView,
    SendInquiryView, AsyncSendInquiryView, AsyncSendInquiryStatusView,
    HealthCheckView, IndexView
)

urlpatterns = [
    path('', IndexView.as_view(), name='index'),
    path('api/search', SearchView.as_view(), name='search'),
    path('api/async_search', AsyncSearchView.as_view(), name='async_search'),
    path('api/async_search/<str:task_id>/batch/<int:batch_index>', AsyncSearchBatchView.as_view(), name='async_search_batch'),
    path('api/async_search/<str:task_id>/status', AsyncSearchStatusView.as_view(), name='async_search_status'),
    path('api/send_inquiry', SendInquiryView.as_view(), name='send_inquiry'),
    path('api/async_send_inquiry', AsyncSendInquiryView.as_view(), name='async_send_inquiry'),
    path('api/async_send_inquiry/<str:task_id>/status', AsyncSendInquiryStatusView.as_view(), name='async_send_inquiry_status'),
    path('api/health', HealthCheckView.as_view(), name='health'),
]