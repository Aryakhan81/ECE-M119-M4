// This code is pretty much the same as what I have for M2 part 2

#include <ArduinoBLE.h>
#include <Arduino_LSM6DS3.h>

#define BLE_UUID_IMU_SERVICE "1101"
#define BLE_UUID_ACCELEROMETER_X "2101"
#define BLE_UUID_ACCELEROMETER_Z "2103"
#define BLE_UUID_GYROSCOPE_Y "3102"

#define BLE_DEVICE_NAME "Elfo"
#define BLE_LOCAL_NAME "Elfo"

#pragma GCC optimize ("-O0")


BLEService IMUService(BLE_UUID_IMU_SERVICE);
BLEFloatCharacteristic accelerometerCharacteristicX(BLE_UUID_ACCELEROMETER_X, BLERead | BLENotify);
BLEFloatCharacteristic accelerometerCharacteristicZ(BLE_UUID_ACCELEROMETER_Z, BLERead | BLENotify);
BLEFloatCharacteristic gyroscopeCharacteristicY(BLE_UUID_GYROSCOPE_Y, BLERead | BLENotify);

float ax, ay, az;
float gx, gy, gz;

void setup() {
  // GOD KNOWS why I need this line
  pinMode(LED_BUILTIN, OUTPUT);

  Serial.begin(9600);
  while (!Serial);  // Block until serial is open

  // initialize IMU
  if (!IMU.begin()) {
    Serial.println("Failed to initialize IMU!");
    while (1);  // Block on failure
  } else {
    Serial.println("IMU initialized.");
  }

  // initialize BLE
  if (!BLE.begin()) {
    Serial.println("Starting Bluetooth® Low Energy module failed!");
    while (1);  // Block on failure
  }

  // set advertised local name and service UUID
  BLE.setAdvertisingInterval(1600);
  BLE.setDeviceName(BLE_DEVICE_NAME);
  BLE.setLocalName(BLE_LOCAL_NAME);
  BLE.setAdvertisedService(IMUService);

  // add characteristics and service
  IMUService.addCharacteristic(accelerometerCharacteristicX);
  IMUService.addCharacteristic(accelerometerCharacteristicZ);
  IMUService.addCharacteristic(gyroscopeCharacteristicY);
  BLE.addService(IMUService);

  accelerometerCharacteristicX.writeValue(0);
  accelerometerCharacteristicZ.writeValue(0);
  gyroscopeCharacteristicY.writeValue(0);

  // start advertising
  BLE.advertise();

  Serial.println("BLE has started, connect to me!");
}

void loop() {
  BLEDevice central = BLE.central();

  // obtain and write accelerometer data
  if (IMU.accelerationAvailable()) {
    IMU.readAcceleration(ax, ay, az);
    accelerometerCharacteristicX.writeValue(ax);
    accelerometerCharacteristicZ.writeValue(az);
  }

  // obtain and write gyroscope data
  if (IMU.gyroscopeAvailable()) {
    IMU.readGyroscope(gx, gy, gz);
    gyroscopeCharacteristicY.writeValue(gy);
  }

  //delay(10);
}
