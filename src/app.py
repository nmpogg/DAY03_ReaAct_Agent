"""
🚀 CORE AGENT APP (Dành cho Role 4: Core Agent Developer)
File chính ghép nối tất cả các thành phần: Tools + Prompts + Test Cases + Multi-Provider.
"""

import json
import os
import re
import sys
from dotenv import load_dotenv

# Đảm bảo import các module cùng thư mục src/ hoạt động mượt mà
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Đảm bảo in ra Tiếng Việt và Emojis không bị lỗi trên Windows Console
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Import các thành phần từ file của Role 2, Role 3 & Multi-Provider Adapter
from tools import AVAILABLE_TOOLS, check_user_exists, OrderSearchInput, search_order_info, CancelOrderInput, cancel_order, ReturnPolicyInput, check_return_eligibility, create_return_ticket
from prompts import CHATBOT_BASELINE_PROMPT, REACT_SYSTEM_PROMPT, MAX_ITERATIONS
from providers import get_llm_provider, MockProvider

load_dotenv()

def load_test_cases():
    """Đọc bộ test cases từ config/test_cases.json của Role 1"""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config_path = os.path.join(base_dir, "config", "test_cases.json")
    
    # Fallback kiểm tra nếu file ở thư mục hiện tại
    if not os.path.exists(config_path):
        config_path = "test_cases.json"
        
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _safe_generate(provider, prompt: str, system_prompt: str = "") -> str:
    response = provider.generate(prompt, system_prompt=system_prompt)
    if isinstance(response, str) and response.startswith("[") and "Exception" in response:
        print("⚠️ LLM provider trả về lỗi, chuyển sang MockProvider để demo local.")
        return MockProvider().generate(prompt, system_prompt=system_prompt)
    return response


def run_baseline_chatbot(user_query: str, provider):
    """
    Dựng Chatbot gốc (Baseline) không có công cụ.
    """
    print(f"\n💬 [CHATBOT BASELINE] Câu hỏi: {user_query}")
    print(f"⚙️ System Prompt: {CHATBOT_BASELINE_PROMPT.strip()}")
    
    # Gọi LLM Provider thực hiện sinh câu trả lời
    response = _safe_generate(provider, user_query, system_prompt=CHATBOT_BASELINE_PROMPT)
    print(f"🤖 Chatbot trả lời:\n{response}")


def _extract_pattern(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(0) if match else None


def _extract_reason(text: str) -> str:
    patterns = [r"lý do\s*[:\-]?\s*([^,.!?]+)", r"vì\s*([^,.!?]+)", r"do\s*([^,.!?]+)"]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return "khách hàng yêu cầu" if "hủy" in text.lower() else "yêu cầu đổi trả"


def _format_order_summary(result: str) -> str:
    try:
        order_info = json.loads(result)
        items = ", ".join([f"{item['name']} ({item['item_id']})" for item in order_info.get('items', [])])
        delivery_date = order_info.get('delivery_date') or 'Chưa xác định'
        return (
            f"Đơn {order_info['order_id']} hiện ở trạng thái '{order_info['status']}', "
            f"ngày giao: {delivery_date}, sản phẩm: {items}."
        )
    except Exception:
        return result


def _select_tool(user_query: str) -> tuple[str | None, tuple]:
    normalized = user_query.lower()
    order_id = _extract_pattern(r"\bORD\d+\b", user_query)
    user_id = _extract_pattern(r"\bUSER\d+\b", user_query)
    phone_number = _extract_pattern(r"\b0\d{8,10}\b", user_query)
    item_id = _extract_pattern(r"\bSP\d+\b", user_query)
    reason = _extract_reason(user_query)

    if "tồn tại" in normalized and user_id:
        return "check_user_exists", (user_id,)

    if "hủy" in normalized and order_id:
        return "cancel_order", (order_id, reason)

    if any(keyword in normalized for keyword in ["đổi trả", "trả hàng", "đổi hàng"]):
        if order_id and item_id:
            return "create_return_ticket", (order_id, item_id, reason)
        if order_id:
            return "check_return_eligibility", (order_id, reason)

    if order_id and phone_number:
        return "search_order_info", (order_id, phone_number)

    return None, ()


def _format_action(tool_name: str, args: tuple) -> str:
    formatted_args = ", ".join(repr(item) for item in args)
    return f"{tool_name}({formatted_args})"


def _parse_llm_action(llm_output: str) -> tuple[str | None, tuple, bool]:
    thought_match = re.search(r"^Thought:\s*(.+)$", llm_output, re.MULTILINE | re.IGNORECASE)
    action_match = re.search(r"^Action:\s*([\w_]+)\[(.*)\]", llm_output, re.MULTILINE | re.IGNORECASE)
    final_match = re.search(r"^Final Answer:\s*(.+)$", llm_output, re.MULTILINE | re.IGNORECASE)

    if final_match:
        return None, (), True
    if not action_match:
        return None, (), False

    tool_name = action_match.group(1)
    args_text = action_match.group(2)
    args = tuple(arg.strip().strip("'\"") for arg in re.split(r"\s*,\s*", args_text) if arg.strip())
    return tool_name, args, False


def run_react_agent(user_query: str, provider):
    """
    Dựng vòng lặp ReAct Agent (Thought -> Action -> Observation) có Guardrails.
    """
    print(f"\n🤖 [REACT AGENT] Câu hỏi: {user_query}")
    llm_input = f"{REACT_SYSTEM_PROMPT}\nUser: {user_query}"
    step = 0

    while step < MAX_ITERATIONS:
        step += 1
        print(f"\n--- 🔄 Vòng lặp ReAct (Step {step}/{MAX_ITERATIONS}) ---")
        llm_output = _safe_generate(provider, llm_input)
        print(f"🧠 LLM Output:\n{llm_output}")

        tool_name, args, is_final = _parse_llm_action(llm_output)
        if is_final:
            final_answer = re.search(r"Final Answer:\s*(.+)$", llm_output, re.MULTILINE | re.IGNORECASE).group(1)
            print(f"🏁 Final Answer: {final_answer}")
            return

        if not tool_name:
            print("⚠️ LLM không trả về Action hợp lệ. Dừng để tránh vòng lặp vô hạn.")
            return

        print(f"🛠️ Action: {_format_action(tool_name, args)}")
        tool_fn = AVAILABLE_TOOLS.get(tool_name)
        if not tool_fn:
            print(f"⚠️ Tool '{tool_name}' không tồn tại trong bộ công cụ hiện tại.")
            return

        observation = tool_fn(*args)
        print(f"👁️ Observation: {observation}")

        if tool_name == "create_return_ticket":
            eligibility = check_return_eligibility(args[0], args[2])
            print(f"👁️ Observation: {eligibility}")
            if eligibility.startswith("Hợp lệ"):
                ticket_response = create_return_ticket(*args)
                print(f"🏁 Final Answer: {ticket_response}")
            else:
                print(f"🏁 Final Answer: {eligibility}")
            return

        if tool_name == "search_order_info":
            final_answer = _format_order_summary(observation)
        else:
            final_answer = observation

        print(f"🏁 Final Answer: {final_answer}")
        return

    print(f"🛡️ GUARDRAIL TRIGGERED: Đã đạt giới hạn tối đa {MAX_ITERATIONS} bước. Ngắt lặp an toàn!")


if __name__ == "__main__":
    print("==================================================")
    print("🏫 ĐẠI HỌC VINUNI - BÀI LAB 3: CHATBOT VS REACT AGENT")
    print("==================================================")
    
    # Khởi tạo Multi-Provider LLM Adapter (Đọc từ biến môi trường LLM_PROVIDER)
    provider = get_llm_provider()
    model_name = getattr(provider, "model_name", "Offline Mock Mode")
    print(f"🔌 LLM Provider đang hoạt động: {provider.__class__.__name__} (Model: {model_name})")
    
    tests = load_test_cases()
    print(f"✅ Đã tải thành công {len(tests)} Test Cases từ config/test_cases.json\n")
    
    # Chạy thử câu test thích hợp cho từng chế độ
    baseline_query = tests[2]["question"]
    react_query = tests[5]["question"]
    
    print("--- DEMO 1: CHẠY TRÊN CHATBOT BASELINE ---")
    run_baseline_chatbot(baseline_query, provider)
    
    print("\n--- DEMO 2: CHẠY TRÊN REACT AGENT ---")
    run_react_agent(react_query, provider)
