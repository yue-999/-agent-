# -*- coding: utf-8 -*-
"""
@PROJECT_NAME   :PycharmProject
@NAME   :graph
@USER   :EDY
@TIME   :2025-09-11 14:59
"""
import json
import re
from typing import Literal, TypedDict

from dotenv import load_dotenv
from langchain.chains.sql_database.query import create_sql_query_chain
from langchain_community.utilities import SQLDatabase
from langchain_ollama import ChatOllama
from langchain_tavily import TavilySearch
from langgraph.constants import END
from langgraph.graph import StateGraph

load_dotenv()


# ========== 定义状态 ==========
class ProcurementState(TypedDict):
    query: str
    history: list[str]  # 传入用户历史 query
    intent: Literal["query_db", "create_order", "update_order", "other", "plan"]  # 用户意图
    db_result: str | None
    exec_result: str | None
    ai_result: str | None
    web_result: str | None
    purchase_order: dict | None
    plan: dict | None


# ========== 定义节点 ==========
def classify_intent(state: ProcurementState):
    """根据用户输入判断意图"""
    history_text = "\n".join([f"- {h}" for h in state["history"]]) if state["history"] else "（无历史记录）"
    prompt = f"""
    你是采购助手，请判断用户需求属于哪类：
    - 如果用户想要查数据库里的供应商/商品/订单 → 输出 "query_db"
    - 如果用户想要下单/生成采购订单 → 输出 "create_order"
    - 如果用户想要修改采购订单 → 输出 "update_order"
    - 其他情况 → 输出 "other"
    以下是用户之前的提问历史：
    {history_text}
    用户输入: {state['query']}
    根据用户历史提问，判断用户需求属于哪类：
    只返回一个标签。
    """
    result = model.invoke(prompt).content.strip().lower()
    if "create" in result or "创建" in state['query']:
        intent = "create_order"
    elif "plan" in result or "计划" in state['query'] or "团队" in state['query'] or "人数" in state['query']:
        intent = "plan"
    elif "update" in result or "修改" in state['query']:
        intent = "update_order"
    elif "query" in result or "查" in state['query']:
        intent = "query_db"
    else:
        intent = "other"
    return {"intent": intent}


def query_db(state: ProcurementState):
    """根据自然语言生成并执行SQL，返回数据库结果"""
    sql_str = ""
    ai_result = ""
    db = SQLDatabase.from_uri(
        'mysql+pymysql://kuaikuai:123456@192.168.100.147:3306/company_info_db'
    )
    chain = create_sql_query_chain(llm=model, db=db)
    history_text = "\n".join([f"- {h}" for h in state["history"]]) if state["history"] else "（无历史记录）"
    # 数据库表及字段整理
    db_schema = {
        "agent_catalog": ["api_code", "name", "type", "description", "created_at", "updated_at"],
        "agent_usage": ["id", "user_id", "api_code", "use_count", "last_used_at"],
        "api_history": ["id", "api_code", "request_params", "response_data", "response_status", "client_ip",
                        "user_agent", "request_duration", "invoker_user_id", "created_at"],
        "api_resources": ["id", "name", "code", "api_path", "http_method", "description", "category", "status",
                          "is_public", "created_at", "updated_at"],
        "auth_group": ["id", "name"],
        "auth_group_permissions": ["id", "group_id", "permission_id"],
        "auth_permission": ["id", "name", "content_type_id", "codename"],
        "contract_assessment_sessions": ["id", "user_id", "session_title", "original_file_name", "file_hash",
                                         "session_data", "status", "created_at", "updated_at", "completed_at"],
        "conversation_message": ["message_id", "session_id", "role", "content", "created_at"],
        "conversation_session": ["session_id", "user_id", "created_at", "updated_at"],
        "django_admin_log": ["id", "action_time", "object_id", "object_repr", "action_flag", "change_message",
                             "content_type_id", "user_id"],
        "django_content_type": ["id", "app_label", "model"],
        "django_migrations": ["id", "app", "name", "applied"],
        "django_session": ["session_key", "session_data", "expire_date"],
        "permission_resources": ["id", "permission_id", "resource_api_id", "permission_level", "created_at"],
        "permissions": ["id", "name", "description", "type", "status", "created_at", "updated_at", "api_path",
                        "http_method", "is_public"],
        "procurement_requirements": ["id", "requirement_id", "content", "parsed_items", "budget_limit",
                                     "urgency_level", "status", "ai_recommendations", "create_time"],
        "product_prices_history": ["record_id", "id", "product_name", "low_price", "high_price", "avg_price",
                                   "change", "date_time", "tips", "crawl_time"],
        "products": ["id", "product_code", "product_name", "unit", "purchase_price", "created_by", "updated_by"],
        "purchase_approval": ["id", "purchase_order_id", "approver_id", "approve_time", "result", "COMMENT"],
        "purchase_order_item": ["id", "purchase_order_id", "product_id", "quantity", "subtotal"],
        "purchase_orders": ["id", "order_number", "supplier_id", "buyer_id", "warehouse", "create_time",
                            "expected_arrival_time", "STATUS"],
        "purchase_payment": ["id", "payment_number", "purchase_order_id", "payment_amount", "payment_time", "payer_id"],
        "purchase_receipt": ["id", "receipt_number", "purchase_order_id", "logistics_company", "receiver_id",
                             "receiver_phone", "receive_time", "received_quantity"],
        "purchase_return_approval": ["id", "return_order_id", "approver_id", "approve_time", "result", "COMMENT"],
        "purchase_return_item": ["id", "return_order_id", "product_id", "quantity", "return_reason", "subtotal"],
        "purchase_return_logistics": ["id", "return_order_id", "logistics_company", "tracking_number", "sender_id",
                                      "send_address", "send_time", "expected_delivery_time"],
        "purchase_return_orders": ["id", "return_order_number", "purchase_order_id", "warehouse", "create_time",
                                   "STATUS", "return_amount", "created_by", "created_by_id", "expected_return_time"],
        "purchase_return_refund": ["id", "refund_number", "return_order_id", "refund_amount", "refund_time", "payee",
                                   "operator_id"],
        "role_permissions": ["id", "role_id", "permission_id", "created_at"],
        "roles": ["id", "name", "description", "status", "created_at", "updated_at"],
        "session_api_history": ["id", "created_at", "api_history_id", "session_id"],
        "suppliers": ["id", "supplier_code", "supplier_name", "address", "contact_person", "contact_phone",
                      "created_by", "updated_by"],
        "tasks": ["id", "user_id", "title", "status", "due_date", "created_at", "updated_at"],
        "user_roles": ["id", "user_id", "role_id", "created_at"],
        "users": ["id", "username", "password", "email", "status", "usci", "business_license", "created_at",
                  "updated_at"]
    }

    # 提示词模板
    if "退货" or "退单" or "退" in state["query"]:
        user_question = f"""
            请基于数据库中已有的表结构，生成一个SQL查询语句：
            1. 必须返回所有字段，使用 `SELECT *`。
            2. 必须关联外键。
            3. 严禁生成 INSERT / UPDATE / DELETE / CREATE / SET 等非查询语句。
            4. 只输出 SQL 语句本身，不要附加说明，也不要加 ```sql ``` 包裹。
            5. 必须关联完整商品信息
            以下是用户之前的提问历史：
            {history_text}
            数据库表及字段（严格使用这些名称）：
            {db_schema}
            创建和修改退单需要用到的信息有：
            {{
                "return_order_number": "",
                "order_number": "",
                "supplier_code": "",
                "supplier_name": "",
                "warehouse": "",
                "supplier_address": "",
                "contact_person": "",
                "contact_phone": "",
                "status": "",
                "create_by": ,
                "create_time": "",
                "expected_arrival_time": "",
                "items": [
                    {{
                        "product": ,
                        "product_name": "",
                        "unit": "",
                        "quantity": ,
                        "purchase_price": "",
                        "subtotal": "",
                        "return_reason": ""
                    }}
                ],
                "total_amount": ""
            }}
            查询需求：{state['query']}
        """
    else:
        user_question = f"""
            请基于数据库中已有的表结构，生成一个SQL查询语句：
            1. 必须返回所有字段，使用 `SELECT *`。
            2. 必须关联外键。
            3. 严禁生成 INSERT / UPDATE / DELETE / CREATE / SET 等非查询语句。
            4. 只输出 SQL 语句本身，不要附加说明，也不要加 ```sql ``` 包裹。
            5. 必须关联完整商品信息
            以下是用户之前的提问历史：
            {history_text}
            数据库表及字段（严格使用这些名称）：
            {db_schema}
            创建和修改订单需要用到的信息有：
            {{
                "order_number": "",
                "supplier_code": "",
                "supplier_name": "",
                "warehouse": "",
                "supplier_address": "",
                "contact_person": "",
                "contact_phone": "",
                "status": "",
                "create_by": ,
                "create_time": "",
                "expected_arrival_time": "",
                "items": [
                    {{
                        "product": ,
                        "product_name": "",
                        "unit": "",
                        "quantity": ,
                        "purchase_price": "",
                        "subtotal": ""
                    }}
                ],
                "total_amount": ""
            }}
            查询需求：{state['query']}
        """

    try:
        # 1. 生成 SQL
        sql_str = chain.invoke({"question": user_question})
        if isinstance(sql_str, dict) and "result" in sql_str:
            sql_str = sql_str["result"]

        # 2. 清理多余前缀
        sql_str = re.sub(r"(?i)^sqlquery:\s*", "", sql_str).strip()
        sql_str = re.sub(r"^```sql\s*", "", sql_str, flags=re.IGNORECASE).strip()
        sql_str = re.sub(r"```$", "", sql_str).strip()
        print(sql_str)
        # 3. 执行 SQL
        result = db.run(sql_str)
        if state['intent'] == "query_db":
            ai_result = model.invoke(
                f"请根据数据库返回的信息{sql_str}，以及用户的请求信息{state['query']}，总结一个分析结果").content
    except Exception as e:
        result = {"error": f"查询失败: {str(e)}"}

    return {"db_result": sql_str, "exec_result": result, "ai_result": ai_result}

def web_search(state: ProcurementState):
    """联网搜索商品信息"""
    history_text = "\n".join([f"- {h}" for h in state["history"]]) if state["history"] else "（无历史记录）"
    query = model.invoke(
        f"请根据用户需求生成联网搜索的关键词，用户的历史提问历史为：{history_text}，简短（一定不超过100字）且包含主要商品名称：{state['query']}").content
    results = search_tool.invoke({"query": query})
    return {"web_result": str(results)}


def create_order(state: ProcurementState):
    """生成采购订单"""
    history_text = "\n".join([f"- {h}" for h in state["history"]]) if state["history"] else "（无历史记录）"
    if "退货" or "退单" or "退" in state["query"]:
        prompt = f"""
            你是采购助手，根据以下信息生成采购订单 JSON。并更新创建时间和期望到达时间。
            用户的历史提问历史为：{history_text}
            用户需求: {state['query']}
            数据库结果: {state['exec_result']}
            联网结果: {state['web_result']}

            返回新退单的 JSON，字段结构必须填写满所有字段，填入的字段要符合Json格式，若历史订单没有相关商品信息，则采用联网结果填入：
            {{
              "return_order_number": "",
              "order_number": "",
              "supplier_code": "",
              "supplier_name": "",
              "warehouse": "",
              "supplier_address":"",
              "contact_person":"",
              "contact_phone":"",
              "status":"draft",
              "create_by":2, //userid,
              "create_time":"2025-09-03T10:00:00Z",
              "expected_arrival_time": "2025-09-10T10:00:00Z",
              "items": [
                {{
                  "product": 1,  // 商品ID，不是商品编码
                  "product_name": "商品A",
                  "unit": "件",
                  "quantity": 10,
                  "purchase_price": "100.00",
                  "subtotal": "1000.00",
                  "return_reason": ""
                }},
                {{
                  "product": 2,
                  "product_name": "商品B",
                  "unit": "个",
                  "quantity": 10,
                  "purchase_price": "50.00",
                  "subtotal": "500.00",
                  "return_reason": ""
                }}
              ],
              "total_amount": "1500.00"
            }}

            ⚠️ 请严格输出 JSON，不要有多余解释。
            """
    else:
        prompt = f"""
    你是采购助手，根据以下信息生成采购订单 JSON。并更新创建时间和期望到达时间。
    用户的历史提问历史为：{history_text}
    用户需求: {state['query']}
    数据库结果: {state['exec_result']}
    联网结果: {state['web_result']}
    
    返回新订单的 JSON，字段结构必须填写满所有字段，填入的字段要符合Json格式，若历史订单没有相关商品信息，则采用联网结果填入：
    {{
      "order_number": "",
      "supplier_code": "",
      "supplier_name": "",
      "warehouse": "",
      "supplier_address":"",
      "contact_person":"",
      "contact_phone":"",
      "status":"draft",
      "create_by":2, //userid,
      "create_time":"2025-09-03T10:00:00Z",
      "expected_arrival_time": "2025-09-10T10:00:00Z",
      "items": [
        {{
          "product": 1,  // 商品ID，不是商品编码
          "product_name": "商品A",
          "unit": "件",
          "quantity": 10,
          "purchase_price": "100.00",
          "subtotal": "1000.00"
        }},
        {{
          "product": 2,
          "product_name": "商品B",
          "unit": "个",
          "quantity": 10,
          "purchase_price": "50.00",
          "subtotal": "500.00"
        }}
      ],
      "total_amount": "1500.00"
    }}

    ⚠️ 请严格输出 JSON，不要有多余解释。
    """
    text = model.invoke(prompt).content
    try:
        json_text = re.search(r'```json(.*?)```', text, re.DOTALL)
        # print(json_text)
        json_str = json_text.group(1).strip() if json_text else text
        order = json.loads(json_str)
    except Exception:
        order = {"error": "订单生成失败", "raw": text}
    return {"purchase_order": order}


def update_order(state: ProcurementState):
    """修改采购订单"""
    history_text = "\n".join([f"- {h}" for h in state["history"]]) if state["history"] else "（无历史记录）"
    if "退货" or "退单" or "退" in state["query"]:
        prompt = f"""
        你是采购助手，根据以下信息修改采购订单 JSON。必须根据原订单信息更改，根据用户需求生成新订单，并更新create_time和expected_arrival_time字段。
        用户的历史提问历史为：{history_text}
        用户需求: {state['query']}
        数据库结果: {state['exec_result']}
    
        返回退单更新 JSON，字段结构必须填满所有字段，填入的字段要符合Json格式：
        {{
          "return_order_number": "",
          "order_number": "",
          "supplier_code": "",
          "supplier_name": "",
          "warehouse": "",
          "supplier_address":"",
          "contact_person":"",
          "contact_phone":"",
          "status":"draft",
          "create_by":2, //userid
          "create_time":"2025-09-03T10:00:00Z", // 订单创建时间
          "expected_arrival_time": "2025-09-10T10:00:00Z", // 订单期望到达时间
          "items": [
            {{
              "product": 1,  // 商品ID，不是商品编码
              "product_name": "商品A",
              "unit": "件",
              "quantity": 10,
              "purchase_price": "100.00",
              "subtotal": "1000.00",
              "return_reason": ""
            }},
            {{
              "product": 2,
              "product_name": "商品B",
              "unit": "个",
              "quantity": 10,
              "purchase_price": "50.00",
              "subtotal": "500.00",
              "return_reason": ""
            }}
          ],
          "total_amount": "1500.00"
        }}
    
        ⚠️ 请严格输出 JSON，不要有多余解释。
        """
    else:
        prompt = f"""
        你是采购助手，根据以下信息修改采购订单 JSON。必须根据原订单信息更改，根据用户需求生成新订单，并更新create_time和expected_arrival_time字段。
        用户的历史提问历史为：{history_text}
        用户需求: {state['query']}
        数据库结果: {state['exec_result']}
    
        返回订单更新 JSON，字段结构必须填满所有字段，填入的字段要符合Json格式：
        {{
          "order_number": "",
          "supplier_code": "",
          "supplier_name": "",
          "warehouse": "",
          "supplier_address":"",
          "contact_person":"",
          "contact_phone":"",
          "status":"draft",
          "create_by":2, //userid
          "create_time":"2025-09-03T10:00:00Z", // 订单创建时间
          "expected_arrival_time": "2025-09-10T10:00:00Z", // 订单期望到达时间
          "items": [
            {{
              "product": 1,  // 商品ID，不是商品编码
              "product_name": "商品A",
              "unit": "件",
              "quantity": 10,
              "purchase_price": "100.00",
              "subtotal": "1000.00"
            }},
            {{
              "product": 2,
              "product_name": "商品B",
              "unit": "个",
              "quantity": 10,
              "purchase_price": "50.00",
              "subtotal": "500.00"
            }}
          ],
          "total_amount": "1500.00"
        }}
    
        ⚠️ 请严格输出 JSON，不要有多余解释。
        """
    text = model.invoke(prompt).content
    # print(text)
    try:
        json_text = re.search(r'```json(.*?)```', text, re.DOTALL)
        # print(json_text)
        json_str = json_text.group(1).strip() if json_text else text
        order = json.loads(json_str)
    except Exception:
        order = {"error": "订单生成失败", "raw": text}
    return {"purchase_order": order}


def chat_bot(state: ProcurementState):
    """
    采购助手
    """
    history_text = "\n".join([f"- {h}" for h in state["history"]]) if state["history"] else "（无历史记录）"
    text = f"""
    你是智能采购助手，可以帮助您查询商品信息、下单、修改订单或者规划需求等。
    你需要根据用户的需求，判断用户的意图，然后根据意图执行相应的操作。
    如果是规划采购需求，请引导客户输入团队需求、上个月耗材、下个月规划等。
    下面是用户的历史提问历史为：{history_text}
    用户需求: {state['query']}
    """
    # print(text)
    message = model.invoke(text).content
    return {"ai_result": message.strip()}


def plan(state: ProcurementState):
    """
    规划采购需求
    """
    history_text = "\n".join([f"- {h}" for h in state["history"]]) if state["history"] else "（无历史记录）"
    prompt = f"""
    你是采购助手，请根据用户的需求模拟规划采购需求。返回Json格式：
    {{
      product_list:[[
      "product": "A4纸",
      "Current_inventory": "35包",
      "regular_requirements": "100包",
      "additional_requirements_for_the_meeting": "50包",
      "suggested_purchase_quantity"："115包"
      ],
      ["product": "墨盒",
      "Current_inventory": "3个",
      "regular_requirements": "10个",
      "additional_requirements_for_the_meeting": "5个",
      "suggested_purchase_quantity"："12个"
      ],...
      ]
      "market_trend_analysis": "根据市场趋势，A4纸的价格预计未来30天上涨5%-8%，因此建议按需求量购买。墨盒的价格预计下月中旬下降3%，但考虑到当前库存偏低，建议按需求采购。"
    }}
    
    用户的历史提问历史为：{history_text}
    用户需求: {state['query']}
    """

    text = model.invoke(prompt).content
    try:
        json_text = re.search(r'```json(.*?)```', text, re.DOTALL)
        # print(json_text)
        json_str = json_text.group(1).strip() if json_text else text
        needs = json.loads(json_str)
    except Exception:
        needs = {"error": "需求规划失败", "raw": text}
    return {"plan": needs}


# ========== 构建图 ==========
graph = StateGraph(ProcurementState)

graph.add_node("classify_intent", classify_intent)
graph.add_node("query_db", query_db)
graph.add_node("web_search", web_search)
graph.add_node("create_order", create_order)
graph.add_node("update_order", update_order)
graph.add_node("chat_bot", chat_bot)
graph.add_node("plan", plan)

graph.set_entry_point("classify_intent")

# --- 分支逻辑 ---
# intent 分支：决定进入 query_db
graph.add_conditional_edges(
    "classify_intent",
    lambda state: state["intent"],
    {
        "query_db": "query_db",
        "create_order": "query_db",
        "update_order": "query_db",
        "plan": "plan",
        "other": "chat_bot"
    }
)

# 查询数据库后的分支
graph.add_conditional_edges(
    "query_db",
    lambda state: state["intent"],
    {
        "query_db": END,  # 只查数据库 → 直接结束
        "create_order": "web_search",  # 下单 → 继续走 web_search
        "update_order": "update_order"  # 修改订单 → 继续走 update_order
    }
)

graph.add_edge("web_search", "create_order")
graph.add_edge("create_order", END)
graph.add_edge("update_order", END)
graph.add_edge("chat_bot", END)
graph.add_edge("plan", END)

# ========== 初始化 ==========
# 初始化 OpenAI 模型和 Memory
# model = ChatDeepSeek(model="deepseek-chat", temperature=0.01)
model = ChatOllama(model="Qwen3:32B", temperature=0.01, base_url="http://192.168.100.210:11434")
search_tool = TavilySearch(max_results=3, topic="general")
procurement_agent = graph.compile()
