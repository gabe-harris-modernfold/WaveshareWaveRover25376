# ROS mode (ROS 2)

Target: **ROS 2 Jazzy on the offload server** (project architecture). The robot's Orange Pi Zero 2W is a thin node: it bridges the ESP32 serial link, forwards LiDAR and camera, and runs the link watchdog, with no SLAM or Nav2 on the robot. See [architecture](../project/architecture.md). The graph below runs on the server. With link option A, `wave_rover_driver` reaches the ESP32 through the Zero's network bridge (to be implemented). With option B, `wave_rover_driver` and the LiDAR node run on the Zero and everything else on the server.

```
 teleop / Nav2 ─/cmd_vel─► wave_rover_driver ─(core.Rover, serial JSON)─► ESP32 ─► motors
                              ├─► /imu/data          sensor_msgs/Imu          (T:1002, polled at imu_poll_hz)
                              ├─► /battery_state     sensor_msgs/BatteryState (T:1001 "v")
                              ├─► /tof/points        sensor_msgs/PointCloud2  (front ToF, up to 64 points in tof_link; only with tof_stream_ms)
                              └─► /wave_rover/raw    std_msgs/String          (every feedback line)
 wave_rover_description ─► robot_state_publisher ─► TF (base_footprint, base_link, wheels, imu_link, tof_link, laser)
 LD19 ─(LiDAR USB-C, 230400)─► ldlidar_stl_ros2 ─► /scan ─► rf2o_laser_odometry ─► /odom ─► slam_toolbox / Nav2
```

## Packages (`ros/src`)

| Package | Contents |
|---|---|
| `wave_rover_driver` | Python node `wave_rover_node`; params in `config/driver.yaml` |
| `wave_rover_description` | `urdf/wave_rover.urdf.xacro` (track 0.125, wheelbase 0.097, wheel r 0.040), `display.launch.py` |
| `wave_rover_bringup` | `bringup.launch.py` = description + driver; put Nav2 / SLAM params in `config/` |

## Build and run

```bash
cd ros
rosdep install --from-paths src -y --ignore-src
pip install -e ../core
colcon build --symlink-install
source install/setup.bash
ros2 launch wave_rover_bringup bringup.launch.py port:=/dev/ttyUSB0
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```

Serial port: on the Orange Pi Zero 2W, the 40-pin UART, expected at `/dev/ttyS0` ⚠️ once its console is freed ([setup](../guides/orange-pi-setup.md#5-serial-link-to-the-esp32-header-pins-810)). The launch files still default to `/dev/serial0`, so pass `port:=/dev/ttyS0`. Other hosts: USB-C CP2102 `/dev/ttyUSB0`, Pi 5 `/dev/ttyAMA0`, with the
serial console disabled ([host-computer](../subsystems/host-computer/README.md)).

## Driver parameters

| Param | Default | Notes |
|---|---|---|
| `port`, `baud` | `/dev/ttyUSB0`, 115200 | n/a |
| `track_width` | 0.125 | Firmware value. Raise it if turns undershoot (skid steer) |
| `max_wheel_speed` | 0.85 | m/s at T:1 = 0.5. Calibrate |
| `deadband` | 0.02 | Commands below this are sent as 0 |
| `cmd_timeout_s` | 0.5 | Driver stops if `/cmd_vel` goes quiet |
| `keepalive_hz` | 5 | Re-sends the last command (firmware heartbeat 3 s) |
| `imu_poll_hz` | 20 | `T:126` polling rate |
| `tof_stream_ms` | 0 (off) | 200 = the board reads the front ToF 5 times a second (`T:152`) and each frame is published as `tof/points`: x, y, z, range, zone in `tof_link`, the zones that see the rover itself left out. For a Nav2 obstacle or voxel layer on the server. Written 2026-12-28, **not run under ROS** ⚠️ ([spec](../project/tof-point-cloud-spec.md)) |
| `tof_pitch_deg`, `tof_height_m`, `tof_flip` | 13.0, 0.100, `hv` | Only used to tell which zones see the rover; where the cloud sits comes from the URDF's `tof_joint` |
| `accel_scale`, `gyro_scale` | mg→m/s², °/s→rad/s | **Unverified** units; check at rest |

## Design notes

- **Odometry:** no encoders, so the driver publishes no `/odom`. Use `rf2o_laser_odometry` (proven by `waver_ros` and
  `amurshid`) or Cartographer, and fuse IMU gyro with `robot_localization`. Treat IMU yaw as low-confidence.
- **`T:13` vs `T:1`:** both are open-loop on this robot. The driver uses `T:1` with its own calibrated kinematics.
- **Safety:** two watchdogs: driver `cmd_timeout_s`, and firmware heartbeat (can be tightened with `{"T":136,"cmd":1000}`).

## Community-proven settings

| Setting | Value | Source |
|---|---|---|
| DDS on Pi 4 | Cyclone DDS, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` | waver_ros |
| Nav2 RPP (spin deadband) | `max_angular_accel: 200.0`, `rotate_to_heading_angular_vel: 10.0`, `max_rotational_vel: 10.0` | amurshid |
| Realistic max speed | 0.8 m/s | amurshid |
| LD19 | `ldlidar_stl_ros2`, `ld19.launch.py`, 230400 baud, frame `base_laser` / `laser` | Waveshare tutorial |
| Footprint | ≈ 0.194 × 0.168 m rectangle | spec |
