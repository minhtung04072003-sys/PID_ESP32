🚀 Phiên bản v1.0.0: Hệ thống điều khiển động cơ PID & PCNT phần cứng ESP32 (Lõi RPS)

<br>

## 📝 Mô tả dự án

Kho lưu trữ này chứa toàn bộ mã nguồn chương trình (firmware) và hệ thống giao diện giám sát (GUI) giúp điều khiển tốc độ động cơ DC 775 đạt độ chính xác cao bằng vi điều khiển **ESP32**. 

Thay vì sử dụng các hàm ngắt phần mềm (software interrupts) gây tiêu tốn tài nguyên và dễ bị nhiễu, hệ thống này khai thác triệt để ngoại vi **Bộ đếm xung phần cứng (PCNT)** tích hợp sẵn bên trong chip ESP32 để tự động đọc dữ liệu Encoder độc lập, giúp tối ưu hóa hiệu suất vi điều khiển về mức 0% CPU.

Lõi thuật toán điều khiển PID được thiết kế và tính toán hoàn toàn dựa trên đơn vị **Vòng/giây (RPS)**. Cải tiến này giúp triệt tiêu hoàn toàn các hiện tượng đồ thị bị răng cưa giật cục do sai số số hóa rời rạc gây ra ở tua cao, làm phẳng thảm đồ thị đáp ứng một cách mịn màng. 

Để tối ưu hóa trải nghiệm vận hành, hệ thống kết nối trực tiếp với một giao diện đồ thị thời gian thực **Python GUI - Phiên bản Light Emerald** để phục vụ việc tinh chỉnh tham số và quan sát đặc tuyến dòng chạy.

<br>

### Các tính năng cốt lõi:

* **Khối PCNT phần cứng:** Đếm xung tốc độ cao hoàn toàn tự động, tích hợp bộ lọc nhiễu phần cứng (Hardware Filter) chuyên dụng giúp dập tắt hoàn toàn nhiễu tia lửa điện từ chổi than động cơ 775.

* **Lõi toán học RPS:** Thu nhỏ dải sai số đầu vào, gọt phẳng các dao động thô và ổn định phổ tinh chỉnh PID.

* **Thuật toán Anti-Windup chống bão hòa:** Thiết lập van khóa giới hạn trực tiếp cho khâu tích phân trong dải $[0 - 255]$, ngăn chặn hiện tượng tràn năng lượng tích lũy gây phóng trớn (Windup) khi động cơ bị kẹt trục.

* **Sẵn sàng cho Ziegler-Nichols:** Cấu trúc mã nguồn chuẩn hóa để tìm bộ tham số thông qua phương pháp đo chu kỳ dao động tới hạn thực nghiệm.

---

<br>
