from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from ..service_layer import Text2SQLService


_service = Text2SQLService()


@api_view(["POST"])
@permission_classes([AllowAny])
def generate_sql(request):
    question = request.data.get("question")
    if not question:
        return Response({"error": "question is required"}, status=status.HTTP_400_BAD_REQUEST)

    state = _service.answer(question)
    if state.get("error"):
        return Response({"error": state["error"]}, status=status.HTTP_400_BAD_REQUEST)

    return Response(
        {
            "sql": state.get("sql"),
            "sql_explanation": state.get("sql_explanation"),
            "result": state.get("result"),
        }
    )
