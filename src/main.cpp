#include<Arduino.h>
#include "driver/pcnt.h" // Thư viện cấu hình bộ đếm xung phần cứng độc lập của ESP32

// Cấu hình các thông số PWM cho ESP32 từ code của bạn
const int pwmPin = 25;       // Chân GPIO xuất xung PWM sang driver
const int pwmChannel = 0;    // Kênh PWM
const int frequency = 1000;  // Tần số 1 kHz giúp FET mát
const int resolution = 8;    // Độ phân giải 8-bit (Giá trị Duty từ 0 đến 255)

// Cấu hình thông số Encoder của bạn
const int encoderPin = 5;       // Chân đọc xung Encoder (GPIO5)
const int encoderRes = 600;     // Độ phân giải Encoder: 600 xung / vòng
const int pulsesPerRound = encoderRes * 2; // Đếm cả 2 sườn (CHANGE) = 1200 xung/vòng

// Cấu hình khối PCNT
const pcnt_unit_t pcntUnit = PCNT_UNIT_0; // Sử dụng khối PCNT số 0

// Các biến phục vụ tính toán tốc độ
int16_t currentPulses = 0;   // Biến lấy giá trị từ thanh ghi phần cứng PCNT
long totalPulses = 0;        
long lastPulses = 0;            

// Biến định thời gian lấy mẫu (Sampling Time) 
unsigned long lastTime = 0;
const unsigned long sampleTime = 50; // 50 mili giây 

// CÁC BIẾN PHỤC VỤ THUẬT TOÁN PID (Đã chuyển sang đơn vị Vòng/giây - RPS)
float targetRPM = 0;   // Lưu trữ giá trị RPM nhận từ Serial để hiển thị
float targetRPS = 0;   // Tốc độ đặt mục tiêu (Vòng/giây) -> Dùng làm gốc tính toán PID
float currentRPS = 0;  // Tốc độ thực tế đo được (Vòng/giây) -> Dùng làm gốc tính toán PID
float currentRPM = 0;  // Giá trị RPM quy đổi ngược lại để bắn lên đồ thị Python

// HẰNG SỐ PID THỰC NGHIỆM
// Lưu ý: Khi chuyển sang đơn vị RPS, dải sai số nhỏ đi 60 lần nên bạn hoàn toàn có thể 
// tăng hệ số Kp, Ki, Kd lên lớn hơn cấu hình cũ nếu thấy động cơ đáp ứng chậm.
float Kp = 0.15;  
float Ki = 0.45;  
float Kd = 0.005; 

float error = 0, lastError = 0;
float pTerm = 0, iTerm = 0, dTerm = 0;
float pidOutput = 0;

// Hàm khởi tạo bộ đếm xung phần cứng PCNT độc lập
void initHardwarePCNT() {
    pcnt_config_t pcnt_config;
    
    pcnt_config.pulse_gpio_num = encoderPin; 
    pcnt_config.ctrl_gpio_num = PCNT_PIN_NOT_USED; 
    pcnt_config.channel = PCNT_CHANNEL_0;
    pcnt_config.unit = pcntUnit;
    
    pcnt_config.pos_mode = PCNT_COUNT_INC;   
    pcnt_config.neg_mode = PCNT_COUNT_INC;   
    
    pcnt_config.lctrl_mode = PCNT_MODE_KEEP; 
    pcnt_config.hctrl_mode = PCNT_MODE_KEEP;
    
    pcnt_config.counter_h_lim = 32000;
    pcnt_config.counter_l_lim = -32000;

    pcnt_unit_config(&pcnt_config);

    // KÍCH HOẠT BỘ LỌC NHIỄU PHẦN CỨNG (Hardware Filter)
    pcnt_set_filter_value(pcntUnit, 100);
    pcnt_filter_enable(pcntUnit);

    pcnt_counter_clear(pcntUnit);
    pcnt_counter_resume(pcntUnit);
}

void setup() {
  Serial.begin(115200);
  
  pinMode(pwmPin, OUTPUT);
  digitalWrite(pwmPin, LOW);
  
  initHardwarePCNT();
  
  ledcSetup(pwmChannel, frequency, resolution);
  ledcAttachPin(pwmPin, pwmChannel);
  ledcWrite(pwmChannel, 0); 
  
  lastTime = millis();
  
  Serial.println("--- HE THONG PID HARDWARE PCNT (LÕI RPS) DA KICH HOAT ---");
}

void loop() {
  // 1. KHỐI GIAO TIẾP SERIAL - NHẬN TỐC ĐỘ ĐẶT (RPM) & THAM SỐ PID TỪ GIAO DIỆN
  if (Serial.available() > 0) {
    String inputStr = Serial.readStringUntil('\n');
    inputStr.trim(); 
    
    if (inputStr.startsWith("SET,")) {
      int firstComma = inputStr.indexOf(',');
      int secondComma = inputStr.indexOf(',', firstComma + 1);
      int thirdComma = inputStr.indexOf(',', secondComma + 1);
      int fourthComma = inputStr.indexOf(',', thirdComma + 1);
      
      if (firstComma != -1 && secondComma != -1 && thirdComma != -1 && fourthComma != -1) {
        float newTarget = inputStr.substring(firstComma + 1, secondComma).toFloat();
        float newKp = inputStr.substring(secondComma + 1, thirdComma).toFloat();
        float newKi = inputStr.substring(thirdComma + 1, fourthComma).toFloat();
        float newKd = inputStr.substring(fourthComma + 1).toFloat();
        
        if (newTarget >= 0 && newTarget <= 4000) {
          targetRPM = newTarget;
          targetRPS = targetRPM / 60.0; // QUY ĐỔI MỤC TIÊU SANG VÒNG/GIÂY (RPS)
          Kp = newKp;
          Ki = newKi;
          Kd = newKd;
          
          Serial.print(">> ACK_UPDATED: ");
          Serial.print(targetRPM); Serial.print(" RPM | ");
          Serial.print(targetRPS); Serial.print(" RPS | ");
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
    
    // --- BƯỚC A: ĐO TỐC ĐỘ THỰC TẾ (RPS) BẰNG PHẦN CỨNG PCNT ---
    pcnt_get_counter_value(pcntUnit, &currentPulses);
    pcnt_counter_clear(pcntUnit); 
    
    long deltaPulses = currentPulses; 
    
    // TÍNH TOÁN VẬN TỐC THEO ĐƠN VỊ VÒNG/GIÂY (RPS)
    // Công thức: (deltaPulses / pulsesPerRound) * (1000 / sampleTime)
    currentRPS = ((float)deltaPulses / (float)pulsesPerRound) * (1000.0 / (float)sampleTime);
    
    if (deltaPulses <= 0) currentRPS = 0; 
    
    // Quy đổi ngược lại RPM để phục vụ mục đích gửi lên đồ thị hiển thị
    currentRPM = currentRPS * 60.0;

    // --- BƯỚC B: TÍNH TOÁN BỘ PID VẬN TỐC (LÕI RPS) ---
    error = targetRPS - currentRPS; // Sai số tính theo Vòng/giây (Dải sai số rất mịn)
    
    // 1. Thành phần Tỷ lệ (Proportional)
    pTerm = Kp * error;
    
    // 2. Thành phần Tích phân (Integral)
    iTerm += Ki * error * ((float)sampleTime / 1000.0);
    
    // Thuật toán ANTI-WINDUP (Chặn biên tích phân trong dải PWM 8-bit)
    if (iTerm > 255) iTerm = 255;
    else if (iTerm < 0) iTerm = 0;
    
    // 3. Thành phần Đạo hàm (Derivative)
    dTerm = Kd * (error - lastError) / ((float)sampleTime / 1000.0);
    lastError = error; 
    
    // Tổng hợp kết quả ngõ ra PID
    pidOutput = pTerm + iTerm + dTerm;
    
    // Ràng buộc ngõ ra nằm trong dải Duty 8-bit của Driver (0 đến 255)
    if (pidOutput > 255) pidOutput = 255;
    if (pidOutput < 0)   pidOutput = 0;
    
    // --- BƯỚC C: XUẤT PWM ĐIỀU KHIỂN ---
    if (targetRPS == 0) {
      ledcWrite(pwmChannel, 0); 
      iTerm = 0; // Reset tích phân tránh giật giắc cơ khí khi kích hoạt lại
    } else {
      ledcWrite(pwmChannel, (int)pidOutput); 
    }
    
    // --- BƯỚC D: XUẤT ĐỒ THỊ REAL-TIME (Vẫn trả về chuỗi định dạng RPM cũ để Python đọc) ---
    Serial.print("Target_RPM:");  Serial.print(targetRPM);  Serial.print(",");
    Serial.print("Current_RPM:"); Serial.print(currentRPM); Serial.print(",");
    Serial.print("Output_PWM:");  Serial.println(pidOutput);
    
    lastTime = currentTime; 
  }
}