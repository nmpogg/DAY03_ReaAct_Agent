"""
🎓 VinUni Lab 3 — Streamlit Demo: Chatbot vs ReAct Agent
Giao diện trực quan để so sánh hai kiến trúc AI side-by-side.
Sử dụng giao diện Streamlit mặc định (tự động theo Sáng/Tối của hệ thống).
"""

import sys
import os
import json
import re
import time
import streamlit as st

# --- PATH SETUP ---
sys.path.append(os.path.join(os.path.dirname(__file__), "src"))

from tools import AVAILABLE_TOOLS
from prompts import CHATBOT_BASELINE_PROMPT, REACT_SYSTEM_PROMPT, MAX_ITERATIONS
from providers import get_llm_provider

# ─────────────────────────────────────────────────────────────────────────────
# PAGE CONFIG
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Lab 3 — Chatbot vs ReAct Agent",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────────────────────────────────────
# SESSION STATE
# ─────────────────────────────────────────────────────────────────────────────
if "history"   not in st.session_state: st.session_state.history   = []
if "provider"  not in st.session_state: st.session_state.provider  = None

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def load_test_cases():
    path = os.path.join(os.path.dirname(__file__), "config", "test_cases.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _safe_generate(provider, prompt: str, system_prompt: str = "") -> str:
    from providers import MockProvider
    try:
        response = provider.generate(prompt, system_prompt=system_prompt)
    except Exception as e:
        response = f"[Exception]: {str(e)}"
    if response is None:
        response = "[LLM trả về None — kiểm tra API key hoặc model name]"
    if isinstance(response, str) and response.startswith("[") and "Exception" in response:
        return MockProvider().generate(prompt, system_prompt=system_prompt)
    return response


def _parse_llm_action(llm_output: str):
    if not llm_output:
        return None, [], False
    final_match = re.search(r"^Final Answer:\s*(.+)$", llm_output,
                            re.MULTILINE | re.IGNORECASE | re.DOTALL)
    if final_match:
        return None, [], True
    action_match = re.search(r"^Action:\s*([\w_]+)\[([^\]]*)\]", llm_output,
                             re.MULTILINE | re.IGNORECASE)
    if not action_match:
        return None, [], False
    tool_name = action_match.group(1).strip()
    args_text  = action_match.group(2).strip()
    args = ([arg.strip().strip("'\"")
             for arg in re.split(r",(?=(?:[^'\"]*['\"][^'\"]*['\"])*[^'\"]*$)", args_text)
             if arg.strip()]
            if args_text else [])
    return tool_name, args, False


def _extract_final_answer(llm_output: str) -> str:
    if not llm_output:
        return ""
    match = re.search(r"^Final Answer:\s*(.+)$", llm_output,
                      re.MULTILINE | re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else llm_output.strip()


def _extract_thought(llm_output: str) -> str:
    if not llm_output or not isinstance(llm_output, str):
        return ""
    match = re.search(r"^Thought:\s*(.+?)(?=\nAction:|\nFinal Answer:|$)",
                      llm_output, re.MULTILINE | re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


# ─────────────────────────────────────────────────────────────────────────────
# CHATBOT BASELINE
# ─────────────────────────────────────────────────────────────────────────────
def run_chatbot(query: str, provider) -> dict:
    start = time.time()
    response = _safe_generate(provider, query, system_prompt=CHATBOT_BASELINE_PROMPT)
    return {"answer": response, "elapsed": time.time() - start, "tool_calls": 0, "steps": []}


# ─────────────────────────────────────────────────────────────────────────────
# REACT AGENT
# ─────────────────────────────────────────────────────────────────────────────
def run_react(query: str, provider) -> dict:
    start = time.time()
    conversation = f"User: {query}\n"
    last_action  = (None, ())
    steps, tool_calls, final_answer = [], 0, ""

    for step_i in range(1, MAX_ITERATIONS + 1):
        llm_output = _safe_generate(provider, conversation, system_prompt=REACT_SYSTEM_PROMPT)
        thought    = _extract_thought(llm_output)
        tool_name, args, is_final = _parse_llm_action(llm_output)

        if is_final:
            final_answer = _extract_final_answer(llm_output)
            steps.append({"step": step_i, "thought": thought, "action": None,
                          "observation": None, "final": final_answer, "type": "final"})
            break

        if not tool_name:
            final_answer = "Xin lỗi, gặp sự cố xử lý yêu cầu. Vui lòng liên hệ Hotline 1900-xxxx."
            steps.append({"step": step_i, "thought": thought, "action": None,
                          "observation": None, "final": final_answer, "type": "guardrail"})
            break

        current_action = (tool_name, tuple(args))
        if current_action == last_action:
            final_answer = f"Phát hiện vòng lặp lặp lại (tool '{tool_name}'). Dừng an toàn."
            steps.append({"step": step_i, "thought": thought, "action": f"{tool_name}{list(args)}",
                          "observation": None, "final": final_answer, "type": "guardrail"})
            break
        last_action = current_action

        tool_fn    = AVAILABLE_TOOLS.get(tool_name)
        action_str = f"{tool_name}[{', '.join(args)}]"
        if not tool_fn:
            available   = ", ".join(AVAILABLE_TOOLS.keys())
            observation = f"Tool '{tool_name}' không tồn tại. Hợp lệ: [{available}]"
            steps.append({"step": step_i, "thought": thought, "action": action_str,
                          "observation": observation, "type": "error"})
            conversation += f"\n{llm_output}\nObservation: {observation}\n"
            continue

        try:
            observation = tool_fn(*args)
            tool_calls += 1
        except Exception as e:
            observation = f"Lỗi khi gọi tool: {str(e)}"

        steps.append({"step": step_i, "thought": thought, "action": action_str,
                      "observation": observation, "type": "action"})
        conversation += f"\n{llm_output}\nObservation: {observation}\n"
    else:
        final_answer = f"Yêu cầu vượt quá {MAX_ITERATIONS} bước. Vui lòng liên hệ Hotline 1900-xxxx."
        steps.append({"step": MAX_ITERATIONS, "thought": "", "action": None,
                      "observation": None, "final": final_answer, "type": "guardrail"})

    return {"answer": final_answer, "elapsed": time.time() - start,
            "tool_calls": tool_calls, "steps": steps}


# ─────────────────────────────────────────────────────────────────────────────
# RENDER TRACE — Tối giản bằng markdown và native elements
# ─────────────────────────────────────────────────────────────────────────────
def render_trace(steps: list):
    if not steps:
        return
    for s in steps:
        stype = s.get("type", "action")
        st.markdown(f"**── Step {s['step']} ──────────────────────────────**")

        if s.get("thought"):
            st.info(f"💭 **Thought:**\n\n{s['thought']}")

        if s.get("action"):
            st.code(f"⚡ Action: {s['action']}", language=None)

        if s.get("observation"):
            obs = str(s["observation"])
            try:
                parsed = json.loads(obs)
                st.code("👁 Observation:\n" + json.dumps(parsed, ensure_ascii=False, indent=2),
                        language="json")
            except Exception:
                st.success(f"👁 **Observation:**\n\n{obs}")

        if s.get("final"):
            if stype == "guardrail":
                st.error(f"🛡️ **Guardrail kích hoạt:**\n\n{s['final']}")
            else:
                st.warning("✅ **Final Answer:**")
                st.markdown(s["final"])

        st.divider()


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🏫 VinUni Lab 3")
    st.markdown("**Chatbot vs ReAct Agent**")
    st.divider()

    st.markdown("### ⚙️ Cấu hình")
    provider_name = st.selectbox(
        "LLM Provider",
        ["gemini", "openai", "anthropic", "openrouter", "mock"],
        index=0,
        help="Chọn provider AI. Cần API key tương ứng trong file .env",
    )
    mode = st.radio(
        "Chế độ chạy",
        ["🤖 ReAct Agent", "💬 Chatbot Baseline", "⚔️ So sánh cả hai"],
        index=0,
    )

    st.divider()
    st.markdown("### 📋 Test Cases mẫu")
    try:
        test_cases = load_test_cases()
        for tc in test_cases[:8]:
            icon  = tc["category"][0] if tc["category"] else "◾"
            label = f"{icon} #{tc['id']} {tc['question'][:38]}…"
            if st.button(label, key=f"tc_{tc['id']}", use_container_width=True):
                st.session_state["prefill_query"] = tc["question"]
                st.rerun()
    except Exception:
        st.warning("Không tải được test cases")

    st.divider()
    st.markdown("### 🛡️ Guardrails")
    st.markdown(f"- **MAX_ITERATIONS**: `{MAX_ITERATIONS}`")
    st.markdown("- Phát hiện vòng lặp lặp lại")
    st.markdown("- Tool không tồn tại → tự sửa")
    st.markdown("- Safe fallback khi timeout")

    if st.button("🗑️ Xóa lịch sử chat", use_container_width=True):
        st.session_state.history = []
        st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# MAIN CONTENT
# ─────────────────────────────────────────────────────────────────────────────

st.title("🤖 Lab 3 — Chatbot vs ReAct Agent")
st.markdown("Trực quan hóa vòng lặp **Thought → Action → Observation** và so sánh kiến trúc AI.")

# Stats row
c1, c2, c3, c4 = st.columns(4)
with c1: st.metric("🛠️ Tools", "5", help="check_user · search_order · cancel · check_return · create_ticket")
with c2: st.metric("🔄 Max Steps", MAX_ITERATIONS)
with c3: st.metric("📋 Test Cases", "17")
with c4: st.metric("💬 Lịch sử", len(st.session_state.history))

st.divider()

# ─── INPUT BOX ───
prefill = st.session_state.pop("prefill_query", "")
query   = st.chat_input(
    "Nhập câu hỏi hoặc chọn Test Case từ sidebar… "
    "(VD: Đơn ORD101 SĐT 0987654321 đang ở trạng thái gì?)"
)
if prefill and not query:
    query = prefill


# ─── RENDER CHAT HISTORY ───
def _render_msg(msg: dict):
    _mode = msg.get("mode", "react")
    if _mode == "compare":
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("**💬 Chatbot Baseline**")
            st.info(msg["chatbot_answer"])
            _cb = msg.get("chatbot_meta", {})
            st.caption(f"⏱ {_cb.get('elapsed', 0):.1f}s | 🔧 {_cb.get('tool_calls', 0)} tools")
        with col_b:
            st.markdown("**🤖 ReAct Agent**")
            st.success(msg["agent_answer"])
            _am = msg.get("agent_meta", {})
            st.caption(f"⏱ {_am.get('elapsed', 0):.1f}s | 🔧 {_am.get('tool_calls', 0)} tools | 🔄 {len(_am.get('steps', []))} bước")
            with st.expander("🔍 Xem Trace Log", expanded=False):
                render_trace(msg.get("agent_steps", []))
    elif _mode == "react":
        st.success(msg["content"])
        meta = msg.get("meta", {})
        st.caption(f"⏱ {meta.get('elapsed', 0):.1f}s | 🔧 {meta.get('tool_calls', 0)} tool calls | 🔄 {len(meta.get('steps', []))} bước")
        if msg.get("steps"):
            with st.expander("🔍 Xem Trace Log", expanded=False):
                render_trace(msg["steps"])
    else:  # chatbot
        st.info(msg["content"])
        meta = msg.get("meta", {})
        st.caption(f"⏱ {meta.get('elapsed', 0):.1f}s | 💬 Chatbot Baseline")


for msg in st.session_state.history:
    if msg["role"] == "user":
        with st.chat_message("user"):
            st.markdown(msg["content"])
    else:
        with st.chat_message("assistant"):
            _render_msg(msg)


# ─── PROCESS NEW QUERY ───
if query:
    st.session_state.history.append({"role": "user", "content": query})
    with st.chat_message("user"):
        st.markdown(query)

    # Init provider
    if (st.session_state.provider is None or
            getattr(st.session_state.provider, "_provider_name", "") != provider_name):
        st.session_state.provider = get_llm_provider(provider_name)
        st.session_state.provider._provider_name = provider_name
    provider = st.session_state.provider

    with st.chat_message("assistant"):
        if "So sánh" in mode:
            # ── SO SÁNH CẢ HAI ──
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown("**💬 Chatbot Baseline**")
                with st.spinner("Đang xử lý…"):
                    cb_result = run_chatbot(query, provider)
                st.info(cb_result["answer"])
                st.caption(f"⏱ {cb_result['elapsed']:.1f}s | 🔧 {cb_result['tool_calls']} tools")
            with col_b:
                st.markdown("**🤖 ReAct Agent**")
                with st.spinner("Đang suy luận…"):
                    ag_result = run_react(query, provider)
                st.success(ag_result["answer"])
                st.caption(f"⏱ {ag_result['elapsed']:.1f}s | 🔧 {ag_result['tool_calls']} tools | 🔄 {len(ag_result['steps'])} bước")
                with st.expander("🔍 Xem Trace Log", expanded=True):
                    render_trace(ag_result["steps"])

            st.session_state.history.append({
                "role": "assistant", "mode": "compare",
                "chatbot_answer": cb_result["answer"],
                "agent_answer":   ag_result["answer"],
                "chatbot_meta":   cb_result,
                "agent_meta":     ag_result,
                "agent_steps":    ag_result["steps"],
            })

        elif "ReAct" in mode:
            # ── REACT AGENT ──
            with st.spinner("🧠 Agent đang suy luận…"):
                result = run_react(query, provider)
            st.success(result["answer"])
            st.caption(f"⏱ {result['elapsed']:.1f}s | 🔧 {result['tool_calls']} tool calls | 🔄 {len(result['steps'])} bước")
            with st.expander("🔍 Xem Trace Log", expanded=True):
                render_trace(result["steps"])

            st.session_state.history.append({
                "role": "assistant", "mode": "react",
                "content": result["answer"],
                "meta":    result,
                "steps":   result["steps"],
            })

        else:
            # ── CHATBOT BASELINE ──
            with st.spinner("💬 Chatbot đang trả lời…"):
                result = run_chatbot(query, provider)
            st.info(result["answer"])
            st.caption(f"⏱ {result['elapsed']:.1f}s | 💬 Chatbot Baseline (0 tool calls)")

            st.session_state.history.append({
                "role": "assistant", "mode": "chatbot",
                "content": result["answer"],
                "meta":    result,
            })
