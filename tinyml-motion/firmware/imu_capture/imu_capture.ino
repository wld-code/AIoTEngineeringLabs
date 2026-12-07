// AIoT Engineering, Lab 7-8: accelerometer capture firmware.
//
// ---- IMU selection by board revision ----------------------------------------------
// Nano 33 BLE Sense original (ABX00031): nothing to change, LSM9DS1 IMU.
// Nano 33 BLE Sense Rev2 (ABX00069)    : uncomment the next line, BMI270 IMU.
//   (with the workspace scripts, REV=rev2 ./scripts/compile.sh ... does the same)
// #define NANO_REV2
#if defined(NANO_REV2)
#include <Arduino_BMI270_BMM150.h>  // official Arduino library, Rev2
const char kImuName[] = "BMI270";
const char kBoardRevision[] = "rev2";
const char kWrongBoard[] = "BMI270 not found: original board? Comment out #define NANO_REV2.";
#else
#include <Arduino_LSM9DS1.h>        // official Arduino library, original board
const char kImuName[] = "LSM9DS1";
const char kBoardRevision[] = "original";
const char kWrongBoard[] = "LSM9DS1 not found: Rev2 board? Uncomment #define NANO_REV2.";
#endif
// Both libraries provide the same IMU object: acceleration in g, rotation in deg/s.

// Reads a new acceleration sample if the sensor has one; false otherwise.
static bool read_accel(float& x, float& y, float& z) {
  return IMU.accelerationAvailable() && IMU.readAcceleration(x, y, z) == 1;
}

// Text protocol, one command per line (ending in \n), at 115200 baud:
//
//   computer -> board: INFO                 board -> computer: INFO firmware=... board_revision=... imu=... odr_nominal_hz=...
//   computer -> board: START <recording_id> board -> computer: BEGIN recording_id=... (same fields as INFO)
//                                                              seq,t_us,ax_g,ay_g,az_g
//                                                              0,0,0.01234,-0.00567,0.95812
//                                                              1,8432,...            (one sample per line)
//   computer -> board: STOP                 board -> computer: END recording_id=... n=<number of samples>
//
// - seq: sample counter, reset to 0 at every START, with no hole or duplicate on the board;
// - t_us: instant the sample was READ on the board (micros()), relative to the first
//   sample; this is not the time of reception on the computer;
// - ax_g..az_g: acceleration in g, 5 decimals.
// A lost sample (board blocked because the computer no longer reads fast enough) shows
// in t_us (abnormal interval), not in seq: the computer must detect it (Lab 7-8 quality check).
// Every error is reported on a line starting with ERROR.

constexpr char kFirmware[] = "imu_capture 0.2.0";
constexpr int kMaxIdLen = 40;

bool imu_ok = false;
bool recording = false;
char recording_id[kMaxIdLen + 1] = "";
uint32_t seq = 0;
uint32_t t0_us = 0;
char cmd[64];
int cmd_len = 0;

static void print_info_fields() {
  Serial.print(" firmware=");
  Serial.print(kFirmware);
  Serial.print(" board_revision=");
  Serial.print(kBoardRevision);
  Serial.print(" imu=");
  Serial.print(kImuName);
  Serial.print(" odr_nominal_hz=");
  Serial.println(imu_ok ? IMU.accelerationSampleRate() : NAN);
}

static bool valid_id(const char* s) {
  const int n = strlen(s);
  if (n == 0 || n > kMaxIdLen) return false;
  for (int i = 0; i < n; ++i) {
    const char c = s[i];
    if (!(isalnum(c) || c == '_' || c == '-')) return false;
  }
  return true;
}

static void stop_recording() {
  Serial.print("END recording_id=");
  Serial.print(recording_id);
  Serial.print(" n=");
  Serial.println(seq);
  recording = false;
}

static void handle_command(char* line) {
  if (strcmp(line, "INFO") == 0) {
    Serial.print("INFO");
    print_info_fields();
    if (!imu_ok) {
      Serial.print("ERROR imu_begin: ");
      Serial.println(kWrongBoard);
    }
  } else if (strncmp(line, "START ", 6) == 0) {
    if (!imu_ok) {
      Serial.print("ERROR imu_begin: ");
      Serial.println(kWrongBoard);
    } else if (recording) {
      Serial.println("ERROR already_recording");
    } else if (!valid_id(line + 6)) {
      Serial.println("ERROR invalid_recording_id (1 to 40 characters A-Z a-z 0-9 _ -)");
    } else {
      strcpy(recording_id, line + 6);
      seq = 0;
      recording = true;
      Serial.print("BEGIN recording_id=");
      Serial.print(recording_id);
      print_info_fields();
      Serial.println("seq,t_us,ax_g,ay_g,az_g");
      float ax, ay, az;
      read_accel(ax, ay, az);  // drop a possibly stale sample
    }
  } else if (strcmp(line, "STOP") == 0) {
    if (recording) {
      stop_recording();
    } else {
      Serial.println("ERROR not_recording");
    }
  } else if (line[0] != '\0') {
    Serial.print("ERROR unknown_command ");
    Serial.println(line);
  }
}

static void poll_serial() {
  while (Serial.available() > 0) {
    const char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      cmd[cmd_len] = '\0';
      handle_command(cmd);
      cmd_len = 0;
    } else if (cmd_len < static_cast<int>(sizeof cmd) - 1) {
      cmd[cmd_len++] = c;
    }
  }
}

void setup() {
  Serial.begin(115200);
  imu_ok = IMU.begin();
}

void loop() {
  poll_serial();
  if (!recording) return;

  float ax, ay, az;
  if (!read_accel(ax, ay, az)) return;
  const uint32_t now = micros();
  if (seq == 0) t0_us = now;

  Serial.print(seq);
  Serial.print(',');
  Serial.print(now - t0_us);
  Serial.print(',');
  Serial.print(ax, 5);
  Serial.print(',');
  Serial.print(ay, 5);
  Serial.print(',');
  Serial.println(az, 5);
  ++seq;
}
