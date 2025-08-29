from django.urls import path
from django.views.generic import TemplateView
from user.ContractAgent.controller import contract_controller

app_name = 'contract_agent'

urlpatterns = [
    # 合同分析相关接口（主路由前缀在项目urls中为 /contract/）
    path('analyze/', contract_controller.analyze_contract, name='analyze_contract'),
    path('advanced-analysis/', contract_controller.advanced_contract_analysis, name='advanced_contract_analysis'),
    path('sessions/', contract_controller.sessions, name='sessions'),
    path('sessions/<uuid:session_id>/messages/', contract_controller.session_messages, name='session_messages'),

    path('advanced-analysis/stream/', contract_controller.advanced_contract_analysis_stream, name='advanced_contract_analysis_stream'),
    path('chat/stream/', contract_controller.contract_chat_stream, name='contract_chat_stream'),
    path('session/<uuid:session_id>/delete/', contract_controller.delete_session, name='delete_session'),
    path('history/', contract_controller.get_analysis_history, name='get_analysis_history'),
    path('statistics/', contract_controller.get_analysis_statistics, name='get_analysis_statistics'),
    path('compare/',contract_controller.compare_pdfs, name='compare_pdfs'),


    # 测试页面
    path('test/stream/', TemplateView.as_view(template_name='contract_stream_test.html'), name='contract_stream_test'),

    path('get/time/',contract_controller.get_time,name='get_time'),
]
