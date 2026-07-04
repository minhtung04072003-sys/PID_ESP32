#include<Arduino.h>

// Cấu hình các thông số PWM cho ESP32 từ code của bạn
const int pwmPin = 25;       // Chân GPIO xuất xung PWM sang driver
const int pwmChannel = 0;    // Kênh PWM
const int frequency = 1000;  // Tần số 1 kHz giúp FET mát
const int resolution = 8;    // Độ phân giải 8-bit (Giá trị Duty từ 0 đến 255)

// Cấu hình thông số Encoder của bạn
const int encoderPin = 5;       // Chân đọc xung Encoder (GPIO5)
const int encoderRes = 600;     // Độ phân giải Encoder: 600 xung / vòng

// Do cấu hình ngắt CHANGE, 1 chu kỳ xung sẽ kích hoạt ngắt 2 lần (sườn lên và sườn xuống)
// Vì vậy, số xung thực tế đếm được trên 1 vòng sẽ bị nhân đôi lên thành 1200.
const int pulsesPerRound = encoderRes * 2; 

// Các biến đếm xung Encoder
volatile long pulseCount = 0;   
long lastPulses = 0;            

// Biến định thời gian lấy mẫu (Sampling Time) 
unsigned long lastTime = 0;
const unsigned long sampleTime = 50; // 50 mili giây (Lý tưởng cho động cơ 775 tốc độ cao)

// Các biến phục vụ thuật toán PID
float targetRPM = 0;   // Tốc độ đặt mong muốn nhận từ Serial (Vòng/phút)
float currentRPM = 0;  // Tốc độ thực tế đo được từ Encoder (Vòng/phút)

// HẰNG SỐ PID THỰC NGHIỆM (Sẽ được cập nhật động từ Python gửi xuống)
float Kp = 0.15;  
float Ki = 0.45;  
float Kd = 0.005; 

float error = 0, lastError = 0;
float pTerm = 0, iTerm = 0, dTerm = 0;
float pidOutput = 0;

// Hàm ngắt đếm xung (Chuyển sang CHANGE để tăng độ nhạy với phần cứng hiện tại)
void IRAM_ATTR encoderISR() {
  pulseCount++;
}

void setup() {
  Serial.begin(115200);
  
  // NGUYÊN TẮC AN TOÀN: Ép chân PWM về LOW ngay khi khởi động
  pinMode(pwmPin, OUTPUT);
  digitalWrite(pwmPin, LOW);
  
  // Cấu hình chân Encoder nhận xung
  pinMode(encoderPin, INPUT);
  // Bắt ngắt CHANGE để lọc bớt lỗi xung không xuống hẳn mức 0V của mạch
  attachInterrupt(digitalPinToInterrupt(encoderPin), encoderISR, CHANGE);
  
  // Cấu hình bộ điều khiển PWM của ESP32 từ code của bạn
  ledcSetup(pwmChannel, frequency, resolution);
  ledcAttachPin(pwmPin, pwmChannel);
  ledcWrite(pwmChannel, 0); // Khởi đầu dừng động cơ
  
  lastTime = millis();
  
  // Gửi gói tin chào mừng, giao diện Python sẽ bỏ qua các dòng text này một cách an toàn
  Serial.println("--- HE THONG PID VAN TOC 775 DA KICH HOAT ---");
}

void loop() {
  // 1. KHỐI GIAO TIẾP SERIAL - NHẬN TỐC ĐỘ ĐẶT & THAM SỐ PID TỪ GIAO DIỆN PYTHON
  // Định dạng chuỗi Python gửi xuống: "SET,targetRPM,Kp,Ki,Kd\n"
  if (Serial.available() > 0) {
    String inputStr = Serial.readStringUntil('\n');
    inputStr.trim(); // Xóa khoảng trắng thừa hoặc ký tự điều hướng dòng \r
    
    if (inputStr.startsWith("SET,")) {
      // Phân tách chuỗi bằng dấu phẩy
      int firstComma = inputStr.indexOf(',');
      int secondComma = inputStr.indexOf(',', firstComma + 1);
      int thirdComma = inputStr.indexOf(',', secondComma + 1);
      int fourthComma = inputStr.indexOf(',', thirdComma + 1);
      
      // Đảm bảo chuỗi nhận đủ 4 dấu phẩy tương ứng với 4 tham số
      if (firstComma != -1 && secondComma != -1 && thirdComma != -1 && fourthComma != -1) {
        float newTarget = inputStr.substring(firstComma + 1, secondComma).toFloat();
        float newKp = inputStr.substring(secondComma + 1, thirdComma).toFloat();
        float newKi = inputStr.substring(thirdComma + 1, fourthComma).toFloat();
        float newKd = inputStr.substring(fourthComma + 1).toFloat();
        
        // Kiểm tra an toàn giới hạn tốc độ tối đa cho động cơ 775 (0 - 4000 RPM)
        if (newTarget >= 0 && newTarget <= 4000) {
          targetRPM = newTarget;
          Kp = newKp;
          Ki = newKi;
          Kd = newKd;
          
          // Phản hồi ngược lại lên Python để xác nhận (ACK) đã nhận lệnh thành công
          Serial.print(">> ACK_UPDATED: ");
          Serial.print(targetRPM); Serial.print(" | ");
          Serial.print(Kp); Serial.print(" | ");
          Serial.print(Ki); Serial.print(" | ");
          Serial.println(Kd);
        }
      }
    }
  }

  // 2. KHỐI ĐỊNH THÌ LẤY MẪU CHU KỲ CỐ ĐỊNH 50MS ĐỂ TÍNH TOÁN PID
  unsigned long currentTime = millis();
  if (currentTime - lastTime >= sampleTime) {
    
    // --- BƯỚC A: ĐO TỐC ĐỘ THỰC TẾ (RPM) ---
    noInterrupts(); // Khóa ngắt tạm thời để bảo vệ dữ liệu biến long
    long currentPulses = pulseCount;
    interrupts();   // Mở lại ngắt liền
    
    long deltaPulses = currentPulses - lastPulses;
    lastPulses = currentPulses;
    
    // Tính RPM: (deltaPulses / pulsesPerRound) * (1000 / sampleTime) * 60 giây
    currentRPM = ((float)deltaPulses / (float)pulsesPerRound) * (1000.0 / (float)sampleTime) * 60.0;
    
    if (deltaPulses == 0) currentRPM = 0; // Ép về 0 tránh sai số số thực lơ lửng

    // --- BƯỚC B: TÍNH TOÁN BỘ PID VAN TOC ---
    error = targetRPM - currentRPM; // Tính sai số hiện tại
    
    // 1. Thành phần Tỷ lệ (Proportional)
    pTerm = Kp * error;
    
    // 2. Thành phần Tích phân (Integral) - Triệt tiêu sai số xác lập
    // dt = sampleTime / 1000.0 (đổi ra giây)
    iTerm += Ki * error * ((float)sampleTime / 1000.0);
    
    // Thuật toán ANTI-WINDUP: Giới hạn iTerm không cho vượt quá công suất PWM (0-255)
    if (iTerm > 255) iTerm = 255;
    else if (iTerm < 0) iTerm = 0;
    
    // 3. Thành phần Đạo hàm (Derivative) - Giảm chấn và chống vọt lố tốc độ
    dTerm = Kd * (error - lastError) / ((float)sampleTime / 1000.0);
    lastError = error; // Lưu sai số cho chu kỳ sau
    
    // Tổng hợp kết quả ngõ ra PID
    pidOutput = pTerm + iTerm + dTerm;
    
    // Ràng buộc ngõ ra nằm trong dải Duty 8-bit của Driver (0 đến 255)
    if (pidOutput > 255) pidOutput = 255;
    if (pidOutput < 0)   pidOutput = 0;
    
    // --- BƯỚC C: XUẤT PWM ĐIỀU KHIỂN ---
    if (targetRPM == 0) {
      ledcWrite(pwmChannel, 0); // Nếu đặt tốc độ bằng 0, dừng hẳn động cơ ngay
      iTerm = 0;                // Reset thành phần tích phân để tránh giật cơ khi chạy lại
    } else {
      ledcWrite(pwmChannel, (int)pidOutput); // Bơm duty thực tế ra FET
    }
    
    // --- BƯỚC D: XUẤT ĐỒ THỊ REAL-TIME (Python GUI sẽ đọc cấu trúc dòng này) ---
    Serial.print("Target_RPM:");  Serial.print(targetRPM);  Serial.print(",");
    Serial.print("Current_RPM:"); Serial.print(currentRPM); Serial.print(",");
    Serial.print("Output_PWM:");  Serial.println(pidOutput);
    
    lastTime = currentTime; // Đóng mốc chu kỳ định thời
  }
}