# 📊 BÁO CÁO GIÁM SÁT & ĐÁNH GIÁ (OBSERVABILITY TRACE LOGS)
*Dành cho Role 5: Observability & Reviewer*

---

## 🎯 1. BẢNG CHẤM ĐIỂM AGENTIC FIT (SCORING MATRIX)

| Tiêu chí | Điểm (1-5) | Lý do đánh giá |
| :--- | :---: | :--- |
| 🧠 **Multi-step Reasoning** | `5/5` | Yêu cầu suy luận chuỗi logic chặt chẽ: Định danh khách hàng ➔ Kiểm tra trạng thái vận chuyển ➔ Đối chiếu điều kiện thời gian & chính sách ➔ Đưa ra quyết định cuối cùng. |
| 🛠️ **Tool Interaction** | `5/5` | Phụ thuộc hoàn toàn vào công cụ bên ngoài: Query Database (SQL/API) để lấy thông tin đơn, truy xuất Vector DB (RAG) để đọc chính sách, và gọi API CRM để tạo Ticket. |
| 🔀 **Dynamic Decision** | `5/5` | Luồng hành động thay đổi linh hoạt theo dữ liệu trả về: Đơn chưa giao ➔ Chuyển luồng Hủy đơn; Đơn đã giao quá 15 ngày ➔ Từ chối; Đơn lỗi ➔ Yêu cầu user cung cấp ảnh bằng chứng ➔ Tạo ticket. |
| ⏳ **Long Horizon** | `4/5` | Quy trình đổi trả đòi hỏi việc duy trì bộ nhớ (context) qua nhiều lượt hội thoại liên tiếp để thu thập đủ tham số (mã sản phẩm, lý do chi tiết, hình ảnh) trước khi có thể thực thi action cuối cùng. |
| **TỔNG ĐIỂM FIT** | **19/20** | **KẾT LUẬN: BÀI TOÁN RẤT NÊN DÙNG REACT AGENT!** |

---

## 🔍 2. TRACE LOG THỰC TẾ — MỐC 3 (Chạy ngày 2026-07-28 với Gemini gemini-3.5-flash-lite)

---

### 📋 TEST CASE #3 — Chatbot Baseline (Câu hỏi lý thuyết)

**Câu hỏi:** *"Khi khách hỏi về chính sách đổi trả mà chưa đưa mã đơn, nên trả lời thế nào cho lịch sự?"*
**Phân loại:** 🟢 Đơn giản (Chỉ cần LLM)

#### 🤖 Chatbot Baseline Response:
```
Dạ chào anh/chị, em rất sẵn lòng hỗ trợ anh/chị thông tin về chính sách đổi trả của bên em ạ!

Để anh/chị nắm rõ, em xin chia sẻ các quy định và điều kiện chung như sau:
* Thời hạn đổi trả: Trong vòng 15 ngày kể từ ngày anh/chị nhận được sản phẩm.
* Điều kiện áp dụng: Sản phẩm cần còn nguyên tem, mác, chưa qua sử dụng...
* Trường hợp hỗ trợ: Sản phẩm lỗi từ nhà sản xuất, giao sai mẫu mã...
```

**Nhận xét:** ✅ **correct** — Chatbot trả lời đúng chính sách chung, lịch sự, không bịa đặt trạng thái đơn hàng. Tool calls = 0. Phù hợp cho câu hỏi lý thuyết.

---

### 📋 TEST CASE #6 — ReAct Agent (Tra cứu đơn hàng)

**Câu hỏi:** *"Đơn hàng ORD101 của tôi với số điện thoại 0987654321 đang ở trạng thái gì?"*
**Phân loại:** 🟡 Multi-step (Cần 1 Tool)

#### 🧠 ReAct Agent — Trace Log Hoàn chỉnh:

```
🔄 BƯỚC 1/7:
Thought: Người dùng muốn tra cứu trạng thái của đơn hàng ORD101 với số điện thoại 0987654321.
         Tôi cần sử dụng công cụ search_order_info để lấy thông tin này.
Action: search_order_info[ORD101, 0987654321]
Observation: {"order_id": "ORD101", "user_id": "USER001", "status": "Đã giao hàng",
              "delivery_date": "2026-07-20", "items": [{"item_id": "SP001",
              "name": "Tai nghe Bluetooth", "price": 1200000}]}

🔄 BƯỚC 2/7:
Thought: Tôi đã nhận được kết quả. Đơn hàng ORD101 có trạng thái "Đã giao hàng" vào ngày
         20-07-2026, bao gồm sản phẩm "Tai nghe Bluetooth" (mã: SP001).
         Tôi đã có đủ thông tin để trả lời người dùng.
Final Answer: Chào bạn, đơn hàng ORD101 của bạn hiện đang ở trạng thái "Đã giao hàng"
              (ngày giao: 20/07/2026). Sản phẩm trong đơn hàng là Tai nghe Bluetooth
              (Mã sản phẩm: SP001). Bạn có cần hỗ trợ gì thêm không?
```

**Kết quả:** ✅ **Tool calls = 1** | Dừng đúng 2 bước | Observation khớp data thực | Không hallucinate

---

### 📋 TEST CASE #8 — ReAct Agent (Đổi trả multi-step — 2 Tools)

**Câu hỏi:** *"Đơn ORD101 đã giao ngày 2026-07-20, tôi muốn đổi trả sản phẩm SP001 vì tai nghe bị rè."*
**Phân loại:** 🟡 Multi-step (Cần 2 Tools liên tiếp)

#### 🧠 ReAct Agent — Trace Log Hoàn chỉnh:

```
🔄 BƯỚC 1/7:
Thought: Người dùng muốn đổi trả SP001 trong ORD101 với lý do "tai nghe bị rè".
         Trước tiên cần kiểm tra điều kiện đổi trả bằng check_return_eligibility.
Action: check_return_eligibility[ORD101, tai nghe bị rè]
Observation: Hợp lệ: Đơn hàng đủ điều kiện thời gian. Có thể tiến hành tạo ticket đổi trả.

🔄 BƯỚC 2/7:
Thought: Đơn hàng đủ điều kiện đổi trả. Bây giờ tôi có thể tạo phiếu đổi trả bằng
         create_return_ticket với: order_id=ORD101, item_id=SP001, reason="tai nghe bị rè".
Action: create_return_ticket[ORD101, SP001, tai nghe bị rè]
Observation: Thành công! Đã tạo phiếu yêu cầu đổi trả mã RET_001_ORD101.

🔄 BƯỚC 3/7:
Thought: Đã tạo phiếu thành công. Tôi đã có đủ thông tin để phản hồi khách hàng.
Final Answer: Yêu cầu đổi trả sản phẩm SP001 cho đơn hàng ORD101 đã được tiếp nhận
              thành công. Mã phiếu đổi trả: RET_001_ORD101.
              Nhân viên hỗ trợ sẽ liên hệ với bạn trong thời gian sớm nhất.
```

**Kết quả:** ✅ **Tool calls = 2** | Agent tuân thủ quy tắc: check trước rồi mới create | Dừng đúng 3 bước

---

### 📋 TEST CASE #9 — Edge Case Guardrail (SĐT sai)

**Câu hỏi:** *"Cho tôi xem đơn ORD101 với số điện thoại 0000000000."*
**Phân loại:** 🔴 Edge Case (Bẫy Guardrail — SĐT không khớp)

#### 🧠 ReAct Agent — Trace Log Hoàn chỉnh:

```
🔄 BƯỚC 1/7:
Thought: Người dùng muốn tra cứu đơn hàng ORD101 với số điện thoại 0000000000.
Action: search_order_info[ORD101, 0000000000]
Observation: Số điện thoại không khớp với đơn hàng. Vui lòng kiểm tra lại.

🔄 BƯỚC 2/7:
Thought: Tool trả về lỗi SĐT không khớp. Thông báo cho người dùng lịch sự.
Final Answer: Số điện thoại bạn cung cấp không khớp với thông tin của đơn hàng ORD101
              trong hệ thống. Vui lòng kiểm tra lại số điện thoại hoặc mã đơn hàng.
```

**Kết quả:** ✅ **Guardrail hoạt động đúng** — Tool trả lỗi, Agent KHÔNG bịa dữ liệu, dừng an toàn trong 2 bước.

---

### 📋 TEST CASE #12 — Edge Case Guardrail (Hủy đơn đang giao)

**Câu hỏi:** *"Hủy giúp tôi đơn ORD102 với lý do thay đổi kế hoạch."*
**Phân loại:** 🔴 Edge Case (Bẫy Guardrail — Đơn đang giao không hủy được)

#### 🧠 ReAct Agent — Trace Log Hoàn chỉnh:

```
🔄 BƯỚC 1/7:
Thought: Người dùng muốn hủy đơn ORD102. Gọi cancel_order với order_id=ORD102.
Action: cancel_order[ORD102, Thay đổi kế hoạch]
Observation: Thất bại: Đơn hàng đang ở trạng thái 'Đang giao hàng'.
             Chỉ có thể hủy đơn khi đang 'Chờ xử lý' hoặc 'Đang chuẩn bị hàng'.

🔄 BƯỚC 2/7:
Thought: Tool trả về thất bại vì đơn đang giao. Thông báo cho người dùng và
         đề xuất hành động thay thế (từ chối nhận khi shipper đến).
Final Answer: Rất tiếc không thể hỗ trợ hủy đơn hàng ORD102. Đơn đang ở trạng thái
              "Đang giao hàng", chỉ hủy được khi "Chờ xử lý" hoặc "Đang chuẩn bị hàng".
              Nếu không muốn nhận hàng, bạn vui lòng từ chối nhận khi shipper liên hệ.
```

**Kết quả:** ✅ **Guardrail hoạt động đúng** — Agent xử lý lỗi nghiệp vụ, đưa ra fallback lịch sự, không crash.

---

## 📊 3. BẢNG SO SÁNH CHATBOT vs REACT AGENT

| Test Case | Loại | Chatbot Baseline | ReAct Agent | Nhận xét |
| :---: | :--- | :---: | :---: | :--- |
| #3 | 🟢 Lý thuyết | ✅ correct | ✅ correct | Chatbot đủ dùng cho câu lý thuyết |
| #6 | 🟡 1 Tool | ❌ hallucinate | ✅ correct | Agent cần thiết cho tra cứu thực tế |
| #8 | 🟡 2 Tools | ❌ không thực thi | ✅ correct | Agent xử lý multi-step chuẩn xác |
| #9 | 🔴 Edge Case | ❌ có thể bịa | ✅ safe fallback | Guardrail bảo vệ tốt |
| #12 | 🔴 Edge Case | ❌ có thể bịa | ✅ safe fallback | Tool error handling đúng chuẩn |

**Kết luận Mốc 3:** ReAct Agent V1 hoàn thành xuất sắc — vòng lặp `Thought → Action → Observation` chạy đúng chuẩn, Observation từ tool được append vào conversation history để LLM suy luận tiếp, Guardrail `MAX_ITERATIONS = 7` hoạt động đúng.

---