![Arduino](../figures/tutorial-t5-arduino-banner.jpeg)

# Tutorial T5: Arduino Nano 33 BLE Sense startup (Windows, macOS, Linux)

Upload Blink first, then tilt the board and check that all three acceleration channels respond. Lab 6 uses the original Nano 33 BLE Sense. The motion labs also provide Rev2 firmware and use their own pinned CLI setup. You can start those labs directly from the workspace. [TinyML motion setup](../tinyml-motion/README.md)

Allow 15–20 minutes. Bring a Nano 33 BLE Sense and a micro-USB data cable. Check the revision printed on the board or packaging before choosing the IMU library.

## 1. Install the Arduino IDE

Download Arduino IDE 2.x from [arduino.cc/en/software](https://www.arduino.cc/en/software). The same download page works the same way on all three platforms. Grab the one matching your OS.

- **Windows:** run the `.exe` installer and accept the driver-install prompts during setup.
- **macOS:** open the `.dmg` and drag Arduino IDE into Applications.
- **Linux:** download the `.AppImage`, mark it executable, and run it directly, or use your distro's package if it ships a recent-enough version (`snap install arduino`, or check your distro's repo).

```sh
chmod +x arduino-ide_*.AppImage
./arduino-ide_*.AppImage
```

[FIGURE T5-01: Arduino IDE 2.x first launch]
Type: screenshot
Source: TODO, capture during setup

## 2. Install the board package

The Nano 33 BLE runs on a different core than classic Arduino boards, an nRF52840 through Arm Mbed OS, so its support package is separate from the default Arduino AVR boards.

1. Open Tools, then Board, then Boards Manager (or use the boards icon in the left sidebar).
2. Search for "Nano 33 BLE."
3. Install "Arduino Mbed OS Nano Boards" by Arduino.

   [FIGURE T5-02: Boards Manager, "Arduino Mbed OS Nano Boards" package found and Install button visible]
   Type: screenshot
   Source: TODO, capture during setup

This is a sizeable download, since it includes the compiler toolchain, a few minutes depending on your connection.

## 3. Connect the board and select it

Plug the Nano 33 BLE Sense in over USB. It uses native USB. No driver install is needed on macOS or Linux, and modern Windows (10 or 11) recognizes it automatically too.

1. Tools, then Board, then Arduino Mbed OS Nano Boards, then Arduino Nano 33 BLE.
2. Tools, then Port, then select the port that appeared when you plugged the board in.
   - Windows: `COMx`
   - macOS: `/dev/cu.usbmodemXXXX`
   - Linux: `/dev/ttyACM0`, or similar

   [FIGURE T5-03: Arduino IDE Tools menu, Board and Port both set correctly for the Nano 33 BLE]
   Type: screenshot
   Source: TODO, capture during setup

### Linux: serial port permissions

Same `dialout` group requirement as any USB-serial device on Linux.

```sh
sudo usermod -aG dialout $USER
# log out and back in for the group change to take effect
```

If the port does not appear at all, on any OS, try a different USB cable. Many are charge-only and carry no data lines.

## 4. Upload a first sketch: Blink

Confirm the whole toolchain (IDE, board package, driver, upload) works before touching any lab code.

1. File, then Examples, then 01.Basics, then Blink.
2. Click Upload, the right-arrow icon.

The IDE compiles, then uploads. Watch for the tiny amber LED near the USB connector to double-flash briefly. That is the bootloader engaging during upload. Once done, the onboard LED should blink once per second.

[FIGURE T5-04: Blink sketch uploaded successfully, IDE showing "Done uploading"]
Type: screenshot
Source: TODO, capture during setup

If upload fails with a timeout, double-tap the board's RESET button right before clicking Upload. This manually drops it into bootloader mode, a trick classic Arduino boards do not need but this Mbed-based one occasionally does over some USB hubs.

## 5. Install the sensor libraries

In the Library Manager, install the library that matches your board. The Arduino IDE and the pinned motion workspace use separate library folders.

| Board | IMU | Library |
| :---- | :---- | :---- |
| Nano 33 BLE Sense, original (ABX00031) | LSM9DS1 | `Arduino_LSM9DS1` |
| Nano 33 BLE Sense Rev2 (ABX00069) | BMI270 + BMM150 | `Arduino_BMI270_BMM150` |

[FIGURE T5-05: Library Manager with Arduino_LSM9DS1 installed]
Type: screenshot
Source: TODO, capture during setup

## 6. Verify the IMU

Under File → Examples, open `SimpleAccelerometer` from the library you installed in step 5. Upload it and open the Serial Monitor at the baud rate in `Serial.begin(...)`. Tilt the board. The X, Y and Z readings should change.

[FIGURE T5-06: Serial Monitor showing live accelerometer X/Y/Z values changing as the board is tilted]
Type: screenshot
Source: TODO, capture during setup

Close the Serial Monitor when you finish so the next lab can open the port. The audio EDA exercise uses the original board’s microphone through the PDM library bundled with the board core. [Audio dataset exercise](../ch07-eda-dataset-preparation/README.md)

## Troubleshooting

| Symptom | Cause | Fix |
| :---- | :---- | :---- |
| Board does not show under Tools, then Port | Charge-only USB cable, or the board package is not installed yet | Swap the cable. Confirm "Arduino Mbed OS Nano Boards" is installed under Boards Manager. |
| Upload times out or fails | Board did not enter bootloader in time | Double-tap RESET right before clicking Upload |
| `Permission denied` opening the port (Linux) | Not in `dialout` | Run `sudo usermod -aG dialout $USER`, then log out and back in |
| Compile error: `Arduino_LSM9DS1.h: No such file or directory` | Library not installed | Tools, then Manage Libraries, then search and install `Arduino_LSM9DS1` |
| IMU initialization fails | The example uses a library for the other revision | Check the revision and reopen the example from the library in step 5 |
| Two boards plugged in and the wrong one is selected | Multiple Arduino or serial devices connected | Check Tools, then Port carefully, or unplug the other device while flashing |

## Next

Use the original board for [Lab 6](../ch06-imu-streaming/README.md), which streams IMU samples over USB serial. For gesture capture on either revision, go to [Lab 7–8](../ch07-08-acceleration-features/README.md).
