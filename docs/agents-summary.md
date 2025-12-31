# 智能体项目总结：Text2SQL & ContractAgent

## 1. 总览

本项目中主要存在两个面向不同业务场景的智能体：

- **Text2SQL 智能体**  
  将自然语言问题自动转换为 SQL，并执行查询，返回结果和解释。

- **ContractAgent（合同智能体）**  
  对合同文档进行风险分析与对话问答，结合知识库规则与大模型能力，给出结构化风险项和交互式咨询能力。

两者都采用了 **“管道/有向图 + LLM 客户端 + 状态结构”** 的模式，但在业务领域、LLM 使用方式和安全控制策略上有所区别。

---

## 2. Text2SQL 智能体

### 2.1 核心目标

- 将用户的自然语言问题（例如：“查询最近 30 天的订单数量”）转换为可执行的 SQL。
- 自动执行 SQL 并返回结果，同时生成对 SQL 的自然语言解释。
- 对潜在危险 SQL 做安全校验（避免 `DROP` 等破坏性操作）。

### 2.2 主要模块结构

路径主要位于：

- `Text2SQL/service/service_layer/handler.py`
- `Text2SQL/service/pipeline/text2sql.py`
- `Text2SQL/service/graph/builder.py`
- `Text2SQL/service/llm/deepseek.py`
- 以及 `Text2SQL/service/models`, `Text2SQL/service/prompts`, `Text2SQL/service/db` 等

#### 2.2.1 Service 层：`Text2SQLService`

文件：`Text2SQL/service/service_layer/handler.py`

```python
class Text2SQLService:
    def __init__(self, pipeline: Text2SQLPipeline | None = None) -> None:
        self._pipeline = pipeline or Text2SQLPipeline()

    def answer(self, question: str) -> GraphState:
        return self._pipeline.run(question)

    async def aanswer(self, question: str) -> GraphState:
        return await self._pipeline.arun(question)

    def stream_answer(self, question: str) -> Any:
        return self._pipeline.stream(question)
```

- **职责**：为外部（例如 REST 接口）提供统一调用入口。
- 提供三种模式：
  - `answer`：同步一次性返回
  - `aanswer`：异步调用
  - `stream_answer`：流式输出

#### 2.2.2 Pipeline 层：`Text2SQLPipeline`

文件：`Text2SQL/service/pipeline/text2sql.py`

- 初始化时构建/接收一个 `graph`：
  - 默认通过 `build_graph()` 构造 LangGraph 图。
- `_build_config` 使用 `uuid4()` 构造 `thread_id`，用于 LangGraph 的会话/线程区分。
- `run / arun / stream` 方法统一：
  - 输入：`{"question": question}`
  - 调用：`self._graph.invoke / ainvoke / stream(...)`
  - 通过 `config={"configurable": {"thread_id": ...}}` 传入图。

#### 2.2.3 Graph 构建层：`build_graph`

文件：`Text2SQL/service/graph/builder.py`

核心节点定义：

- **`_schema_node`**  
  - 使用 `SchemaLoader()` 从数据库结构中加载 schema。
  - 将格式化后 schema 文本写入 `state["schema_text"]`。

- **`_generate_sql_node`**
  - 使用 `DeepSeekClient` 调用 LLM。
  - 构建 prompt：`build_generation_prompt(state)`（结合 question + schema 等）。
  - 调用 `client.complete(messages)` 得到 LLM 返回内容。
  - 若 `state` 中还没有 `sql` / `sql_explanation`，则：
    - `json.loads(content)`，解析出 `sql` 和 `explanation` 字段，写入 `state["sql"]` 和 `state["sql_explanation"]`。

- **`_validate_node`**
  - 从 `state["sql"]` 中做简单字符串级校验。
  - 过滤关键词：`"drop", "truncate", "alter", "delete", "update", "insert"`。
  - 一旦发现危险词，写入 `state["error"] = "检测到潜在的危险SQL语句"`。

- **`_execute_node`**
  - 若 `state` 中存在 `error`，直接返回（不执行）。
  - 否则调用 `execute_sql(state["sql"])` 执行，结果写入 `state["result"]`。

图结构：

- 节点：`schema` → `generate_sql` → `validate` → `execute`
- 使用 `StateGraph(GraphState)` 组织。
- 使用 `MemorySaver()` 做检查点（可以支持多轮或调试）。

#### 2.2.4 LLM 客户端：`DeepSeekClient`

文件：`Text2SQL/service/llm/deepseek.py`

- 封装了对 DeepSeek Chat Completions 的 HTTP 调用：
  - 使用 `httpx.Client`，从 `get_settings()` 读取 `deepseek_base_url`、`deepseek_api_key`、模型名等。
- `complete(messages)`：
  - 构造 payload：`{"model": ..., "messages": ..., "temperature": 0.0}`。
  - POST `/chat/completions`，返回 `data["choices"][0]["message"]["content"]`。

### 2.3 Web 接口入口

文件：`Text2SQL/service/controller/sql_controller.py`

- 提供 `POST /generate_sql` 接口：
  - 请求体字段：`question`。
  - 校验 `question` 非空，否则 `400`。
  - 调用 `_service.answer(question)` 得到 `state`。
  - 如果有 `state["error"]`，返回 `400`。
  - 否则返回：
    - `sql`
    - `sql_explanation`
    - `result`

### 2.4 流程小结

1. 用户通过 REST 接口提交自然语言问题。
2. `Text2SQLService` 调用 `Text2SQLPipeline` 运行图。
3. 图中依次：
   - 加载数据库 schema。
   - 调用 LLM 生成 SQL + 解释（JSON 格式）。
   - 校验是否存在危险 SQL。
   - 安全时执行 SQL，并写回执行结果。
4. 接口返回 SQL、本次结果和解释文本。

---

## 3. ContractAgent（合同智能体）

### 3.1 核心目标

- 面向“合同风险分析 / 合同内容理解”的智能体。
- 支持：
  - 对合同文件进行批量风险识别（基础/高级分析）。
  - 结合 **知识库规则匹配** 与 **LLM JSON 输出** 两类风险源。
  - 对风险项进行定位（页码、起止位置），并做严重等级标注。
  - 结合会话历史，支持合同相关的聊天问答。

### 3.2 主要模块结构

核心路径集中在：

- `user/ContractAgent/service/agent_service.py`
- `user/ContractAgent/service/agent_pipeline.py`
- `user/ContractAgent/service/chat_pipeline.py`
- `user/ContractAgent/tools/llm_client.py`
- 以及 `user/ContractAgent/models/history_model.py`、`user/index/pojo/...` 等。

### 3.3 Agent 服务入口：`ContractAgent`

文件：`user/ContractAgent/service/agent_service.py`

#### 3.3.1 合同分析主入口

```python
class ContractAgent:
    def __init__(self, contract_data: Dict[str, Any]):
        self.contract_data = contract_data

    def contract_analysze(self) -> Dict[str, Any]:
        """调用合同风险分析器，返回分析结果"""
        file_path = self.contract_data.get("file_path")
        if not file_path or not os.path.exists(file_path):
            return {
                "success": False,
                "error": "合同文件不存在或路径无效"
            }

        analysis_type = self.contract_data.get("analysis_type") or "basic"
        return run_contract_pipeline(file_path, analysis_type)
```

- 输入：`contract_data`（至少包含 `file_path`，可选 `analysis_type`）。
- 校验合同文件是否存在。
- 调用 `run_contract_pipeline(file_path, analysis_type)` 进行实际分析。
  - `analysis_type` 支持 `basic` / `advanced`，高级分析会启用 LLM 能力。

#### 3.3.2 会话与使用统计相关方法

类方法中包含：

- **`select_at_time(user_id)`**  
  按创建时间查询用户会话时间列表。

- **`select_up_time(user_id)`**  
  按更新时间查询用户会话时间列表。

- **`select_cp_time(user_id)`**  
  按完成时间查询用户会话时间列表。

- **`delete_session_by_id(session_id, request_user_id=None, provided_user_id=None)`**  
  - 带有所有权校验的会话删除逻辑，确保只能删除自己会话。

- **`link_history_and_increment_usage(...)`**  
  - 将一次 API 调用历史关联到会话。
  - 同时更新 `AgentUsage`，维护：
    - 使用次数 `use_count`
    - 最近使用时间 `last_used_at`

这些方法将智能体与 **日志审计**、**配额统计**、**权限控制** 紧密结合，便于后续运营和风控。

### 3.4 合同分析 Pipeline：`agent_pipeline.py`

文件片段：`user/ContractAgent/service/agent_pipeline.py`

#### 3.4.1 LLM 调用节点：`node_llm`

```python
def node_llm(state: ContractState) -> ContractState:
    if state.get('analysis_type') != 'advanced':
        state['llm_content'] = None
        return state

    pages = state.get('pages') or []
    combined_text = "\n\n".join([p.get('text', '') for p in pages])
    combined_text = combined_text[:8000]

    client = LLMClient(log_prompts=False, max_tokens=1536, timeout=60, prefer_http=True, temperature=0)
    user_prompt = llm_risks_json_prompt(combined_text)
    messages = build_chat_messages(system_contract_analysis(), user_prompt)
    resp = client.chat(messages)
    state['llm_content'] = resp.get('content') if resp.get('success') else None
    return state
```

- 仅当 `analysis_type == 'advanced'` 时才触发 LLM 调用，降低成本。
- 将合同 `pages` 的文本拼接，并截断到 8000 字符，控制 prompt 长度。
- 调用 `LLMClient`：
  - 构造 system & user prompt（例如 `system_contract_analysis()` + `llm_risks_json_prompt(...)`）。
  - 期望 LLM 返回 **JSON 结构的风险列表**，后续被解析处理。

#### 3.4.2 风险结果整合节点：`node_format`

```python
def node_format(state: ContractState) -> ContractState:
    risks_raw = state.get('risks_raw') or []

    # 优先保留知识库规则匹配的风险
    knowledge_base_risks = []
    llm_risks = []

    # 分离知识库规则匹配的风险和LLM识别的风险
    for r in risks_raw:
        if r.get('rule_name'):
            knowledge_base_risks.append(r)
        else:
            llm_risks.append(r)

    # 合并LLM识别的JSON风险
    llm_json = state.get('llm_content')
    if llm_json:
        ...
        parsed = json.loads(content)
        if isinstance(parsed, dict) and isinstance(parsed.get('risks'), list):
            for r in parsed['risks']:
                desc = (r.get('desc') or '').strip()
                text = (r.get('text') or '').strip()
                level = (r.get('level') or '').strip().lower()
                if desc and level in ('high','medium','low'):
                    llm_risks.append({'desc': desc, 'text': text, 'level': level})
    ...
    # 尝试用 LLM 的 text 片段在每页内进行定位，得到 page/start/end
    pages = state.get('pages') or []
    located_llm_risks = []
    for lr in llm_risks:
        snippet = lr.get('text')
        ...
        for p in pages:
            txt = p.get('text') or ''
            idx = txt.find(snippet)
            if idx != -1:
                # 与知识库风险去重判断
                ...
                located_llm_risks.append({
                    'page': p.get('page', 1),
                    'start': idx,
                    'end': idx + len(snippet),
                    'level': lr.get('level', 'medium'),
                    'desc': lr.get('desc', ''),
                    'text': snippet,
                })
                ...
```

- **多源风险合并策略**：
  - `risks_raw` 中同时存在：
    - 知识库规则匹配的风险（有 `rule_name`）
    - 其他来源的风险（可能是 LLM 等）
  - 将带 `rule_name` 的归为 `knowledge_base_risks`，其余归为 `llm_risks`。

- **LLM JSON 风险解析**：
  - 从 `state['llm_content']` 中解析 JSON（支持被 ```json 代码块包裹的情况）。
  - 从 `parsed['risks']` 中提取字段 `desc`、`text`、`level`，过滤只保留等级在 `high/medium/low` 且描述非空的风险。

- **风险定位**：
  - 根据 LLM 给出的 `text` 片段，在每页 `p['text']` 中查找子串。
  - 若找到，则构建带 `page/start/end` 信息的风险项。
  - 同时避免与已有知识库风险重复（基于 `text` + `desc` 比较）。

整体上，`node_format` 负责将“知识库规则 + LLM JSON”两个来源的风险统一整理为可视化、可定位的结构化结果。

### 3.5 LLM 客户端：`LLMClient`

文件：`user/ContractAgent/tools/llm_client.py`

**关键特性：**

- 可配置多家/多模式：
  - `provider` 默认为 `deepseek`（或通过环境变量 `LLM_PROVIDER` 指定）。
  - 如果是 `deepseek`：
    - `base_url` 从 `LLM_BASE_URL` 或默认值。
    - `api_key` 从 `DEFAULT_API_KEY`。
    - `model` 从 `LLM_MODEL` 或默认模型。
  - 否则走 OpenAI 兼容路径：
    - `OPENAI_API_KEY` / `LLM_MODEL`。

- 为了兼容生态，自动同步环境变量：
  - 设置 `DEEPSEEK_API_KEY` 和 `OPENAI_API_KEY`。

- 两种调用方式：
  - 使用 `langchain_openai.ChatOpenAI` 客户端（如果安装了）。
  - 直接 HTTP 调用 `chat/completions`（OpenAI 兼容）。

- `chat(messages, stream=False, extra_params=None)`：
  - 封装重试、错误处理，统一返回：
    - `{"success": bool, "content": str, "raw": ..., "usage": ..., "error": ...}`。

这一层抽象使得 ContractAgent 的上层逻辑不关注具体 LLM 厂商，方便之后替换为不同模型。

### 3.6 合同对话 Pipeline：`chat_pipeline.py`

文件：`user/ContractAgent/service/chat_pipeline.py`

片段：

```python
def run_contract_chat_pipeline(session_id: str, user_msg: str, stream_cb=None) -> Dict[str, Any]:
    graph = StateGraph(ChatState)
    graph.add_node('load', _node_chat_load_session)
    graph.add_node('build', _node_chat_build_context)
    graph.add_node('llm', _node_chat_llm_stream)
    graph.add_node('persist', _node_chat_persist)

    graph.set_entry_point('load')
    graph.add_edge('load', 'build')
    graph.add_edge('build', 'llm')
    graph.add_edge('llm', 'persist')
    graph.add_edge('persist', END)

    app = graph.compile()
    init: ChatState = {
        'session_id': session_id,
        'user_msg': user_msg,
        'stream_cb': stream_cb,
    }
    final = app.invoke(init)
    return {'content': final.get('answer') or '', 'sources': final.get('sources') or []}
```

- 图结构：
  - `load`：根据 `session_id` 加载合同会话上下文。
  - `build`：构建对话上下文（例如历史对话、合同片段等）。
  - `llm`：流式调用 LLM 生成应答。
  - `persist`：将本轮对话写入 `ContractAssessmentSession`（包括 user/ai 消息）。

- `_node_chat_persist`：
  - 为会话追加 user/ai 消息，并可记录 `context={'action': 'chat'}` 方便区分消息类型。

---

## 4. Text2SQL vs ContractAgent：对比与联系

### 4.1 共同点

- **都采用“有状态图 + LLM + Service 层”的架构**：
  - Text2SQL 使用 `StateGraph(GraphState)`。
  - ContractAgent 聊天与合同分析也使用 `StateGraph(ChatState/ContractState)`。

- **都将 LLM 调用封装为独立客户端**：
  - Text2SQL 使用 `DeepSeekClient`。
  - ContractAgent 使用更通用的 `LLMClient`。

- **都注重安全/风控**：
  - Text2SQL：SQL 级别的危险关键字过滤（防止破坏数据库）。
  - ContractAgent：会话所有权校验、使用统计、日志记录，便于权限控制和审计。

### 4.2 区别

- **业务场景不同**：
  - Text2SQL：数据库查询工具，更偏工具型 Agent。
  - ContractAgent：合同风险与咨询，更偏“行业垂直智能体”。

- **输出结构不同**：
  - Text2SQL：
    - 输出 SQL、解释、查询结果。
  - ContractAgent：
    - 输出合同风险（含等级、文本片段、页码区间），以及支持会话式问答。

- **LLM 调用策略不同**：
  - Text2SQL：
    - 使用固定 DeepSeek 接口。
    - 严格要求模型返回 JSON（含 `sql` 和 `explanation`）。
  - ContractAgent：
    - 使用通用 `LLMClient`，可兼容 DeepSeek / OpenAI。
    - 分为“基础分析（无 LLM 或少用）”与“高级分析（启用 LLM JSON 风险识别）”。

---

## 5. 可扩展点与改进建议（可选）

- **Text2SQL**：
  - 增加 SQL 优化与解释层，将执行计划/慢查询原因纳入解释。
  - 更精细的 SQL 安全校验（基于解析而非纯字符串匹配）。

- **ContractAgent**：
  - 扩展知识库规则体系，引入可视化规则管理。
  - 为 LLM JSON 输出增加更严格的 schema 校验和错误恢复策略。
  - 将风险结果与后续审批流程、OA 系统打通。
