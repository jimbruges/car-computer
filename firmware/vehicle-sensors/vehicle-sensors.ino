/* UNO Q Vehicle Console motion producer.
 * Modulino samples stay timestamped on the MCU; Linux drains bounded batches.
 * There is no CAN transmission or ECU control in this sketch.
 */
#include <Arduino_RouterBridge.h>
#include <Arduino_Modulino.h>
#include <zephyr/kernel.h>
#include <zephyr/random/random.h>
#include <cstdio>
#include <cmath>

ModulinoMovement movement;
struct Sample {
  uint32_t seq, ms;
  float ax, ay, az, gx, gy, gz;
};
constexpr size_t CAPACITY = 128;
constexpr size_t BATCH = 32;
Sample samples[CAPACITY];
size_t head = 0, count = 0;
uint32_t sequence = 0, dropped = 0, bootId = 0;
uint32_t lastSample = 0, lastProbe = 0;
bool sensorReady = false;
struct k_mutex sampleMutex;

void saveSample(const Sample& sample) {
  k_mutex_lock(&sampleMutex, K_FOREVER);
  if (count == CAPACITY) {
    head = (head + 1) % CAPACITY;
    count--;
    dropped++;
  }
  samples[(head + count) % CAPACITY] = sample;
  count++;
  k_mutex_unlock(&sampleMutex);
}

String motionBatch() {
  Sample batch[BATCH];
  size_t n;
  uint32_t lost;
  bool available;
  k_mutex_lock(&sampleMutex, K_FOREVER);
  n = count < BATCH ? count : BATCH;
  for (size_t i = 0; i < n; ++i) batch[i] = samples[(head + i) % CAPACITY];
  head = (head + n) % CAPACITY;
  count -= n;
  lost = dropped;
  available = sensorReady;
  k_mutex_unlock(&sampleMutex);
  char buffer[220];
  std::snprintf(buffer, sizeof(buffer),
    "{\"v\":1,\"source\":\"modulino-movement\",\"boot\":%lu,\"clock_ms\":%lu,\"dropped\":%lu,\"available\":%s,\"samples\":[",
    (unsigned long)bootId, (unsigned long)millis(), (unsigned long)lost, available ? "true" : "false");
  String json(buffer);
  json.reserve(3500);
  for (size_t i = 0; i < n; ++i) {
    const auto& s = batch[i];
    std::snprintf(buffer, sizeof(buffer), "%s[%lu,%lu,%.5f,%.5f,%.5f,%.3f,%.3f,%.3f]",
      i ? "," : "", (unsigned long)s.seq, (unsigned long)s.ms,
      (double)s.ax, (double)s.ay, (double)s.az, (double)s.gx, (double)s.gy, (double)s.gz);
    json += buffer;
  }
  json += "]}";
  return json;
}

void setSensorReady(bool ready) {
  k_mutex_lock(&sampleMutex, K_FOREVER);
  sensorReady = ready;
  k_mutex_unlock(&sampleMutex);
}

void setup() {
  k_mutex_init(&sampleMutex);
  bootId = sys_rand32_get();
  Bridge.begin();
  Bridge.provide("vehicle.motion_batch", motionBatch);
  // UNO Q's Modulino connector uses Wire1, selected by Modulino.begin().
  Modulino.begin();
  setSensorReady(movement.begin());
  lastSample = millis();
}

void loop() {
  const uint32_t now = millis();
  if (!sensorReady && (uint32_t)(now - lastProbe) >= 5000) {
    lastProbe = now;
    setSensorReady(movement.begin());
    lastSample = now;
  }
  if (sensorReady && movement.available() && movement.update()) {
    Sample sample{++sequence, now, movement.getX(), movement.getY(), movement.getZ(),
                  movement.getRoll(), movement.getPitch(), movement.getYaw()};
    if (std::isfinite(sample.ax) && std::isfinite(sample.ay) && std::isfinite(sample.az) &&
        std::isfinite(sample.gx) && std::isfinite(sample.gy) && std::isfinite(sample.gz)) {
      saveSample(sample);
      lastSample = now;
    }
  }
  if (sensorReady && (uint32_t)(now - lastSample) > 1000) setSensorReady(false);
  delay(1);
}
