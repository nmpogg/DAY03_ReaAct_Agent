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
from tools import AVAILABLE_TOOLS, check_return_eligibility, create_return_ticket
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
    
    # Gọi LLM Provider thực hiện sinh câu trả lời (1 LLM call, 0 tool calls)
    response = _safe_generate(provider, user_query, system_prompt=CHATBOT_BASELINE_PROMPT)
    print(f"🤖 Chatbot trả lời:\n{response}")
    return response


def _parse_llm_action(llm_output: str) -> tuple[str | None, list, bool]:
    """
    Parse output của LLM để trích xuất Action hoặc Final Answer.
    Returns: (tool_name, args_list, is_final)
    """
    # Kiểm tra Final Answer trước
    final_match = re.search(r"^Final Answer:\s*(.+)$", llm_output, re.MULTILINE | re.IGNORECASE | re.DOTALL)
    if final_match:
        return None, [], True

    # Tìm Action dạng: tên_tool[arg1, arg2, ...]
    action_match = re.search(r"^Action:\s*([\w_]+)\[([^\]]*)\]", llm_output, re.MULTILINE | re.IGNORECASE)
    if not action_match:
        return None, [], False

    tool_name = action_match.group(1).strip()
    args_text = action_match.group(2).strip()

    # Parse args: split theo dấu phẩy, xử lý chuỗi có/không có dấu nháy
    if args_text:
        args = [arg.strip().strip("'\"") for arg in re.split(r",(?=(?:[^'\"]*['\"][^'\"]*['\"])*[^'\"]*$)", args_text) if arg.strip()]
    else:
        args = []

    return tool_name, args, False


def _extract_final_answer(llm_output: str) -> str:
    """Trích xuất nội dung Final Answer (hỗ trợ multi-line)."""
    match = re.search(r"^Final Answer:\s*(.+)$", llm_output, re.MULTILINE | re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip()
    return llm_output.strip()


def run_react_agent(user_query: str, provider) -> str:
    """
    Vòng lặp ReAct Agent (Thought -> Action -> Observation) có Guardrails đầy đủ.
    
    Logic cốt lõi:
    - Mỗi bước: LLM sinh Thought + Action
    - Hệ thống thực thi Tool lấy Observation thật
    - Observation được append vào conversation history để LLM suy luận bước tiếp theo
    - Kết thúc khi: LLM sinh Final Answer HOẶC đạt MAX_ITERATIONS (Guardrail)
    """
    print(f"\n🤖 [REACT AGENT] Câu hỏi: {user_query}")
    print(f"🛡️ Guardrail: MAX_ITERATIONS = {MAX_ITERATIONS}")
    
    # Khởi tạo conversation: system prompt + câu hỏi người dùng
    # conversation_history là chuỗi text được build dần sau mỗi bước
    conversation_history = f"User: {user_query}\n"
    
    # Theo dõi (tool, args) của bước trước để phát hiện lặp vô hạn
    last_action: tuple[str | None, tuple] = (None, ())
    step = 0

    while step < MAX_ITERATIONS:
        step += 1
        print(f"\n{'='*50}")
        print(f"🔄 VÒNG LẶP REACT — Bước {step}/{MAX_ITERATIONS}")
        print(f"{'='*50}")

        # Gọi LLM với toàn bộ conversation history
        llm_output = _safe_generate(provider, conversation_history, system_prompt=REACT_SYSTEM_PROMPT)
        print(f"🧠 LLM Output:\n{llm_output}")

        # Parse output
        tool_name, args, is_final = _parse_llm_action(llm_output)

        # === TRƯỜNG HỢP 1: Final Answer ===
        if is_final:
            final_answer = _extract_final_answer(llm_output)
            print(f"\n✅ FINAL ANSWER:\n{final_answer}")
            return final_answer

        # === TRƯỜNG HỢP 2: LLM không sinh Action hợp lệ ===
        if not tool_name:
            # Kiểm tra xem LLM có tự trả lời mà không cần tool không (câu hỏi lý thuyết)
            if any(keyword in llm_output for keyword in ["Final Answer:", "Câu trả lời:"]):
                final_answer = _extract_final_answer(llm_output)
                print(f"\n✅ FINAL ANSWER:\n{final_answer}")
                return final_answer
            
            fallback = "Xin lỗi, tôi gặp sự cố khi xử lý yêu cầu này. Vui lòng liên hệ nhân viên CSKH qua Hotline 1900-xxxx để được hỗ trợ trực tiếp."
            print(f"\n⚠️ GUARDRAIL: LLM không sinh Action hợp lệ. Dừng an toàn.")
            print(f"🏁 Safe Fallback: {fallback}")
            return fallback

        # === TRƯỜNG HỢP 3: Phát hiện lặp vô hạn (cùng tool + cùng args) ===
        current_action = (tool_name, tuple(args))
        if current_action == last_action:
            fallback = f"Hệ thống phát hiện vòng lặp lặp lại (tool '{tool_name}' với cùng tham số). Dừng an toàn để tránh vòng lặp vô hạn."
            print(f"\n⚠️ GUARDRAIL: Phát hiện lặp action. {fallback}")
            return fallback
        last_action = current_action

        # === TRƯỜNG HỢP 4: Gọi Tool không tồn tại ===
        tool_fn = AVAILABLE_TOOLS.get(tool_name)
        if not tool_fn:
            available = ", ".join(AVAILABLE_TOOLS.keys())
            observation = f"Lỗi: Tool '{tool_name}' không tồn tại. Các tool hợp lệ: [{available}]. Hãy dùng đúng tên tool."
            print(f"⚠️ Tool không tồn tại: {tool_name}")
            # Append lỗi vào conversation để LLM tự sửa ở bước tiếp
            conversation_history += f"\n{llm_output}\nObservation: {observation}\n"
            continue

        # === TRƯỜNG HỢP 5: Thực thi Tool ===
        print(f"🛠️ ACTION: {tool_name}[{', '.join(args)}]")
        try:
            observation = tool_fn(*args)
        except TypeError as e:
            observation = f"Lỗi tham số khi gọi tool '{tool_name}': {str(e)}. Kiểm tra lại số lượng và kiểu tham số."
        except Exception as e:
            observation = f"Lỗi không mong đợi khi gọi tool '{tool_name}': {str(e)}."

        print(f"👁️ OBSERVATION: {observation}")

        # Append bước hiện tại (LLM output + Observation thật từ Tool) vào conversation history
        # Đây là điểm mấu chốt của ReAct: Observation quay lại làm ngữ cảnh cho Thought tiếp theo
        conversation_history += f"\n{llm_output}\nObservation: {observation}\n"

    # === GUARDRAIL KÍCH HOẠT: Vượt quá MAX_ITERATIONS ===
    fallback = f"Xin lỗi, yêu cầu của bạn cần nhiều bước xử lý hơn mức cho phép ({MAX_ITERATIONS} bước). Vui lòng liên hệ nhân viên CSKH qua Hotline 1900-xxxx để được hỗ trợ trực tiếp."
    print(f"\n🛡️ GUARDRAIL TRIGGERED: Đã đạt giới hạn tối đa {MAX_ITERATIONS} bước. Ngắt lặp an toàn!")
    print(f"🏁 Safe Fallback: {fallback}")
    return fallback


def run_all_tests(provider, mode: str = "react"):
    """Chạy toàn bộ test cases và hiển thị kết quả."""
    tests = load_test_cases()
    print(f"\n{'='*60}")
    print(f"🧪 CHẠY {len(tests)} TEST CASES — Chế độ: {mode.upper()}")
    print(f"{'='*60}")
    
    results = []
    for tc in tests:
        print(f"\n{'─'*60}")
        print(f"📋 Test Case #{tc['id']} | {tc['category']}")
        print(f"❓ Câu hỏi: {tc['question']}")
        print(f"🎯 Kỳ vọng: {tc['expected_behavior']}")
        
        if mode == "chatbot":
            answer = run_baseline_chatbot(tc["question"], provider)
        else:
            answer = run_react_agent(tc["question"], provider)
        
        results.append({
            "id": tc["id"],
            "category": tc["category"],
            "question": tc["question"],
            "expected": tc["expected_behavior"],
            "answer": answer
        })
    
    return results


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
    
    # =========================================================================
    # DEMO 1: CHATBOT BASELINE — Câu hỏi lý thuyết đơn giản (Test Case #3)
    # =========================================================================
    print("\n" + "="*60)
    print("--- DEMO 1: CHATBOT BASELINE (Test Case #3 — Câu hỏi lý thuyết) ---")
    baseline_query = tests[2]["question"]  # id=3: câu hỏi về chính sách
    run_baseline_chatbot(baseline_query, provider)

    # =========================================================================
    # DEMO 2: REACT AGENT — Multi-step tra cứu đơn hàng (Test Case #6)
    # =========================================================================
    print("\n" + "="*60)
    print("--- DEMO 2: REACT AGENT (Test Case #6 — Tra cứu đơn hàng) ---")
    react_query = tests[5]["question"]  # id=6: tra cứu ORD101
    run_react_agent(react_query, provider)

    # =========================================================================
    # DEMO 3: REACT AGENT — Multi-step đổi trả 2 tools (Test Case #8)
    # =========================================================================
    print("\n" + "="*60)
    print("--- DEMO 3: REACT AGENT (Test Case #8 — Đổi trả multi-step) ---")
    return_query = tests[7]["question"]  # id=8: check eligibility rồi create ticket
    run_react_agent(return_query, provider)

    # =========================================================================
    # DEMO 4: REACT AGENT — Edge Case Guardrail (Test Case #9)
    # =========================================================================
    print("\n" + "="*60)
    print("--- DEMO 4: REACT AGENT — GUARDRAIL TEST (Test Case #9 — SĐT sai) ---")
    edge_query = tests[8]["question"]  # id=9: SĐT không khớp
    run_react_agent(edge_query, provider)

    # =========================================================================
    # DEMO 5: REACT AGENT — Edge Case hủy đơn đang giao (Test Case #12)
    # =========================================================================
    print("\n" + "="*60)
    print("--- DEMO 5: REACT AGENT — GUARDRAIL TEST (Test Case #12 — Hủy đơn đang giao) ---")
    cancel_edge_query = tests[11]["question"]  # id=12: hủy ORD102 đang giao
    run_react_agent(cancel_edge_query, provider)
