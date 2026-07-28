import json
import os
import re
import sys
from datetime import datetime
from pydantic import BaseModel, Field

# Đảm bảo in ra Tiếng Việt không bị lỗi font trên Windows Console
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# ==========================================
# 1. MOCK DATA (Cơ sở dữ liệu giả lập)
# ==========================================
MOCK_USERS = {
    "USER001": {"name": "Nguyễn Văn A", "phone": "0987654321"},
    "USER002": {"name": "Trần Thị B", "phone": "0912345678"},
    "USER003": {"name": "Lê Văn C", "phone": "0909090909"}
}

MOCK_ORDERS = {
    # Đã giao, đủ điều kiện trả
    "ORD101": {
        "user_id": "USER001", "phone": "0987654321", "status": "Đã giao hàng", 
        "delivery_date": "2026-07-20", 
        "items": [{"item_id": "SP001", "name": "Tai nghe Bluetooth", "price": 1200000}]
    },
    # Đang giao, không thể hủy, không thể trả
    "ORD102": {
        "user_id": "USER002", "phone": "0912345678", "status": "Đang giao hàng", 
        "delivery_date": None, 
        "items": [{"item_id": "SP002", "name": "Bàn phím cơ", "price": 1500000}]
    },
    # Đã giao, quá hạn trả
    "ORD103": {
        "user_id": "USER001", "phone": "0987654321", "status": "Đã giao hàng", 
        "delivery_date": "2026-06-01", 
        "items": [{"item_id": "SP003", "name": "Chuột Gaming", "price": 800000}]
    },
    # Chờ xử lý, CÓ THỂ HỦY
    "ORD104": {
        "user_id": "USER003", "phone": "0909090909", "status": "Chờ xử lý", 
        "delivery_date": None, 
        "items": [{"item_id": "SP004", "name": "Màn hình 24 inch", "price": 3200000}]
    },
    # Đang chuẩn bị hàng, CÓ THỂ HỦY
    "ORD105": {
        "user_id": "USER003", "phone": "0909090909", "status": "Đang chuẩn bị hàng", 
        "delivery_date": None, 
        "items": [{"item_id": "SP005", "name": "Lót chuột", "price": 150000}]
    }
}

MOCK_RETURN_TICKETS = {}

# ==========================================
# 2. DEFINING TOOLS
# ==========================================

# --- Tool 1: Kiểm tra User ---
class UserCheckInput(BaseModel):
    """Schema đầu vào cho công cụ kiểm tra thông tin và sự tồn tại của người dùng."""
    user_id: str = Field(..., description="Mã người dùng trong hệ thống (ví dụ: 'USER001', 'USER002')")


def check_user_exists(user_id: str) -> str:
    """Kiểm tra xem mã người dùng (User ID) có tồn tại trong hệ thống hay không.

    Args:
        user_id (str): Mã định danh người dùng cần kiểm tra (ví dụ: 'USER001', 'USER002').

    Returns:
        str: Kết quả kiểm tra dạng chuỗi (thông tin người dùng gồm Tên và SĐT nếu tìm thấy, 
             hoặc thông báo không tìm thấy người dùng trong hệ thống).
    """
    user = MOCK_USERS.get(user_id)
    if user:
        return f"Tồn tại: Người dùng {user['name']}, SĐT: {user['phone']}."
    return f"Không tìm thấy người dùng có mã {user_id} trong hệ thống."


# --- Tool 2: Tra cứu đơn hàng ---
class OrderSearchInput(BaseModel):
    """Schema đầu vào cho công cụ tra cứu thông tin chi tiết đơn hàng."""
    order_id: str = Field(..., description="Mã đơn hàng cần tra cứu (ví dụ: 'ORD101')")
    phone_number: str = Field(..., description="Số điện thoại của người nhận để đối soát thông tin")


def search_order_info(order_id: str, phone_number: str) -> str:
    """Tra cứu chi tiết thông tin đơn hàng bao gồm trạng thái, ngày giao và danh sách sản phẩm.

    Args:
        order_id (str): Mã đơn hàng cần tra cứu (ví dụ: 'ORD101').
        phone_number (str): Số điện thoại của người nhận dùng để đối soát.

    Returns:
        str: Chuỗi định dạng JSON chứa đầy đủ thông tin đơn hàng nếu khớp số điện thoại,
             hoặc chuỗi thông báo lỗi/không tìm thấy đơn hàng/không khớp SĐT.
    """
    order = MOCK_ORDERS.get(order_id)
    if not order:
        return f"Hệ thống không tìm thấy đơn hàng mã {order_id}."
    
    # Chuẩn hóa SĐT (xóa khoảng trắng, dấu chấm) để so sánh chính xác hơn
    clean_phone = re.sub(r'\D', '', phone_number)
    if order["phone"] != clean_phone:
        return "Số điện thoại không khớp với đơn hàng. Vui lòng kiểm tra lại."
    
    return json.dumps({
        "order_id": order_id,
        "user_id": order["user_id"],
        "status": order["status"],
        "delivery_date": order["delivery_date"],
        "items": order["items"]
    }, ensure_ascii=False)


# --- Tool 3: Hủy đơn hàng ---
class CancelOrderInput(BaseModel):
    """Schema đầu vào cho công cụ hủy đơn hàng."""
    order_id: str = Field(..., description="Mã đơn hàng cần thực hiện hủy (ví dụ: 'ORD104')")
    reason: str = Field(..., description="Lý do chi tiết khách hàng muốn hủy đơn")


def cancel_order(order_id: str, reason: str) -> str:
    """Thực hiện hủy đơn hàng. Chỉ áp dụng cho đơn hàng ở trạng thái 'Chờ xử lý' hoặc 'Đang chuẩn bị hàng'.

    Args:
        order_id (str): Mã đơn hàng cần hủy (ví dụ: 'ORD104').
        reason (str): Lý do hủy đơn hàng của người dùng.

    Returns:
        str: Chuỗi thông báo kết quả thực hiện (thông báo hủy thành công kèm lý do, 
             hoặc từ chối hủy do trạng thái không cho phép hoặc không tìm thấy đơn).
    """
    order = MOCK_ORDERS.get(order_id)
    if not order:
        return f"Không tìm thấy đơn hàng mã {order_id}."
    
    # Logic kiểm tra trạng thái
    cancellable_statuses = ["Chờ xử lý", "Đang chuẩn bị hàng"]
    if order["status"] in cancellable_statuses:
        order["status"] = "Đã hủy"
        return f"Thành công! Đơn hàng {order_id} đã được hủy. Lý do ghi nhận: {reason}."
    else:
        return f"Thất bại: Đơn hàng đang ở trạng thái '{order['status']}'. Chỉ có thể hủy đơn khi đang 'Chờ xử lý' hoặc 'Đang chuẩn bị hàng'."


# --- Tool 4: Kiểm tra chính sách đổi trả ---
class ReturnPolicyInput(BaseModel):
    """Schema đầu vào cho công cụ kiểm tra điều kiện đổi/trả hàng."""
    order_id: str = Field(..., description="Mã đơn hàng cần kiểm tra chính sách đổi trả (ví dụ: 'ORD101')")
    reason: str = Field(..., description="Lý do khách hàng mong muốn đổi/trả sản phẩm")


def check_return_eligibility(order_id: str, reason: str) -> str:
    """Kiểm tra điều kiện đổi/trả hàng dựa trên trạng thái đơn và hạn 15 ngày kể từ ngày giao hàng.

    Args:
        order_id (str): Mã đơn hàng cần kiểm tra điều kiện đổi trả (ví dụ: 'ORD101').
        reason (str): Lý do muốn đổi/trả sản phẩm.

    Returns:
        str: Chuỗi kết quả đánh giá (hợp lệ đủ điều kiện, từ chối do quá hạn 15 ngày/chưa giao,
             hoặc thông báo lỗi dữ liệu).
    """
    order = MOCK_ORDERS.get(order_id)
    if not order:
        return "Không tìm thấy thông tin đơn hàng."
    
    if order["status"] != "Đã giao hàng":
        return f"Đơn hàng đang ở trạng thái '{order['status']}', chỉ hỗ trợ trả hàng khi đã giao thành công."
    
    # Fix lỗi NoneType nếu delivery_date bị rỗng
    if not order.get("delivery_date"):
        return "Lỗi dữ liệu: Không xác định được ngày giao hàng, vui lòng báo nhân viên CSKH xử lý thủ công."
        
    delivery_date = datetime.strptime(order["delivery_date"], "%Y-%m-%d")
    current_date = datetime.strptime("2026-07-28", "%Y-%m-%d") # Mock ngày hiện tại
    days_since_delivery = (current_date - delivery_date).days
    
    if days_since_delivery > 15:
        return f"Từ chối: Đơn hàng đã giao cách đây {days_since_delivery} ngày (vượt quá thời hạn 15 ngày)."
    
    return "Hợp lệ: Đơn hàng đủ điều kiện thời gian. Có thể tiến hành tạo ticket đổi trả."


# --- Tool 5: Tạo Ticket đổi trả ---
class CreateReturnTicketInput(BaseModel):
    """Schema đầu vào cho công cụ tạo phiếu yêu cầu đổi/trả hàng."""
    order_id: str = Field(..., description="Mã đơn hàng chứa sản phẩm cần trả (ví dụ: 'ORD101')")
    item_id: str = Field(..., description="Mã sản phẩm cụ thể muốn đổi/trả (ví dụ: 'SP001')")
    reason: str = Field(..., description="Lý do chi tiết yêu cầu đổi/trả hàng")


def create_return_ticket(order_id: str, item_id: str, reason: str) -> str:
    """Tạo phiếu (ticket) yêu cầu đổi/trả hàng cho một sản phẩm cụ thể trong đơn hàng.

    Args:
        order_id (str): Mã đơn hàng (ví dụ: 'ORD101').
        item_id (str): Mã sản phẩm nằm trong đơn hàng (ví dụ: 'SP001').
        reason (str): Lý do chi tiết yêu cầu đổi/trả.

    Returns:
        str: Chuỗi kết quả tạo phiếu (thành công kèm mã ticket mới dạng RET_xxx_ORDxxx, 
             hoặc từ chối nếu mã sản phẩm không đúng/đã có ticket trùng lặp).
    """
    order = MOCK_ORDERS.get(order_id)
    if not order:
        return "Lỗi: Không tìm thấy đơn hàng."
        
    # Xác minh item_id có thực sự nằm trong đơn hàng không (Chống Hallucination)
    valid_item_ids = [item["item_id"] for item in order["items"]]
    if item_id not in valid_item_ids:
        return f"Lỗi: Sản phẩm mã {item_id} không có trong đơn hàng {order_id}. Các sản phẩm hợp lệ: {valid_item_ids}"
    
    # Kiểm tra ticket trùng lặp
    for ticket in MOCK_RETURN_TICKETS.values():
        if ticket["order_id"] == order_id and ticket["item_id"] == item_id and ticket["status"] != "Đã hủy":
            return f"Từ chối: Sản phẩm này trong đơn {order_id} đã có ticket yêu cầu đổi trả đang xử lý."

    ticket_id = f"RET_{len(MOCK_RETURN_TICKETS) + 1:03d}_{order_id}"
    MOCK_RETURN_TICKETS[ticket_id] = {
        "order_id": order_id,
        "item_id": item_id,
        "reason": reason,
        "status": "Chờ xử lý",
        "created_at": "2026-07-28"
    }
    
    return f"Thành công! Đã tạo phiếu yêu cầu đổi trả mã {ticket_id}."

AVAILABLE_TOOLS = {
    "check_user_exists": check_user_exists,
    "search_order_info": search_order_info,
    "cancel_order": cancel_order,
    "check_return_eligibility": check_return_eligibility,
    "create_return_ticket": create_return_ticket
}   

# ==========================================
# 3. TEST CHẠY THỬ
# ==========================================
if __name__ == "__main__":
    print("--- 1. Test Kiểm tra User ---")
    print(check_user_exists("USER001"))
    print(check_user_exists("USER999"))
    
    print("\n--- 2. Test Hủy đơn (Hợp lệ) ---")
    print(cancel_order("ORD104", "Tìm thấy chỗ rẻ hơn"))
    
    print("\n--- 3. Test Hủy đơn (Thất bại do Đang giao) ---")
    print(cancel_order("ORD102", "Không muốn mua nữa"))
    
    print("\n--- 4. Test Tạo Ticket (Bắt lỗi sai Item ID) ---")
    print(create_return_ticket("ORD101", "SP999", "Hàng lỗi"))
    
    print("\n--- 5. Test Tạo Ticket (Hợp lệ) ---")
    print(create_return_ticket("ORD101", "SP001", "Tai nghe không lên nguồn"))
