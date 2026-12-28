"""ROS 2 node for the WAVE ROVER.

Subscribes /cmd_vel (geometry_msgs/Twist) and sends open-loop T:1 wheel commands through the shared
`wave_rover` core library. Publishes IMU (T:1002 frames), battery voltage (T:1001 "v") and every raw
feedback line. With tof_stream_ms set it also switches the front ToF's background read on and publishes each
frame as tof/points (sensor_msgs/PointCloud2 in tof_link, up to 64 points: docs/project/tof-point-cloud-spec.md).
The cloud is only forwarded here; anything built from it (costmap layer, spin clouds) runs on the server.
Not run under ROS yet ⚠️: the packing is checked on the PC (core/tests/test_tof_cloud.py), the node is not.

Feedback formats come from the vendor firmware source (reference/vendor-code/WAVE_ROVER_V0.9_firmware):
  T:1001 {"T":1001,"L":pwmL,"R":pwmR,"r":roll_deg,"p":pitch_deg,"y":yaw_deg,"temp":C,"v":volts}
         (on WAVE ROVER L/R echo the commanded PWM, not measured speed)
  T:1002 {"T":1002,"r","p","y","ax","ay","az","gx","gy","gz","mx","my","mz","temp"}
         (accel/gyro unit scaling is unverified; see params accel_scale / gyro_scale)
"""
import json
import math
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from sensor_msgs.msg import BatteryState, Imu, PointCloud2, PointField
from std_msgs.msg import String

from wave_rover import DiffDriveConfig, Rover, SerialTransport
from wave_rover import commands as c
from wave_rover import tof_cloud


def euler_to_quat(roll, pitch, yaw):
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (sr * cp * cy - cr * sp * sy, cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy, cr * cp * cy + sr * sp * sy)


class WaveRoverNode(Node):
    def __init__(self):
        super().__init__("wave_rover")
        p = self.declare_parameter
        port = p("port", "/dev/serial0").value
        baud = p("baud", 115200).value
        self.cmd_timeout = p("cmd_timeout_s", 0.5).value
        self.imu_frame = p("imu_frame", "imu_link").value
        self.publish_orientation = p("publish_orientation", True).value
        self.accel_scale = p("accel_scale", 9.80665 / 1000.0).value   # assumes mg -> m/s^2 (unverified)
        self.gyro_scale = p("gyro_scale", math.pi / 180.0).value      # assumes deg/s -> rad/s (unverified)
        kin = DiffDriveConfig(
            track_width=p("track_width", 0.125).value,
            max_wheel_speed=p("max_wheel_speed", 0.85).value,
            deadband=p("deadband", 0.02).value,
        )
        imu_hz = p("imu_poll_hz", 20.0).value
        # Project firmware from 2026-12-23 (docs/subsystems/communication/serial-link.md). Both off by default.
        self.fast_baud = int(p("fast_baud", 0).value)            # e.g. 921600; 0 = stay at baud
        self.imu_stream_ms = int(p("imu_stream_ms", 0).value)    # e.g. 10: the board pushes every IMU sample; 0 = poll
        # Front ToF as a point cloud (project firmware's sensor poller, {"T":152}). 0 = off, the default; 200 = 5 Hz.
        self.tof_stream_ms = int(p("tof_stream_ms", 0).value)
        self.tof_frame = p("tof_frame", "tof_link").value
        self.tof_mount = tof_cloud.ToFMount(                     # used to drop the zones that see the rover itself
            pitch_deg=p("tof_pitch_deg", 13.0).value, height_m=p("tof_height_m", 0.100).value,
            flip=p("tof_flip", "hv").value)

        self.link = SerialTransport(port, baud)
        self.rover = Rover(self.link, keepalive_hz=p("keepalive_hz", 5.0).value, kinematics=kin)
        self._last_rx = time.monotonic()
        self.rover.add_listener(self._on_feedback)
        self._setup_link()

        self.pub_imu = self.create_publisher(Imu, "imu/data", 10)
        self.pub_bat = self.create_publisher(BatteryState, "battery_state", 10)
        self.pub_raw = self.create_publisher(String, "wave_rover/raw", 50)
        self.pub_tof = self.create_publisher(PointCloud2, "tof/points", 5) if self.tof_stream_ms else None
        self.create_subscription(Twist, "cmd_vel", self._on_cmd_vel, 10)
        if not self.imu_stream_ms:
            self.create_timer(1.0 / imu_hz, lambda: self.rover.send(c.imu_request()))
        self.create_timer(0.1, self._watchdog)
        self._last_cmd = 0.0
        self._moving = False
        self.get_logger().info(f"WAVE ROVER on {port} @ {self.link.baud}")

    def _setup_link(self):
        """Echo off, streams on, and the fast speed when asked for. Run again when the board falls silent: it boots
        at 115200 baud with the streams off."""
        if self.fast_baud:
            self.link.fast_link(self.fast_baud)
        self.rover.send(c.echo(False))
        self.rover.send(c.feedback_continuous(True))
        if self.imu_stream_ms:
            self.rover.send(c.imu_stream(self.imu_stream_ms))
        if self.tof_stream_ms:
            self.rover.send(c.sensor_stream(tof=self.tof_stream_ms))

    def _publish_tof(self, frame):
        """One ToF frame (64 distances as the module sends them) as a cloud in the sensor's own frame. A frame is
        about 0.15 s old when the board has it (a guess, open question 46a): the stamp is the time it reached here."""
        pts = tof_cloud.sensor_points(frame, self.tof_mount)
        m = PointCloud2()
        m.header.stamp = self.get_clock().now().to_msg()
        m.header.frame_id = self.tof_frame
        m.height, m.width = 1, len(pts)
        m.fields = [PointField(name=name, offset=offset, count=1,
                               datatype=PointField.FLOAT32 if kind == "f" else PointField.UINT8)
                    for name, offset, kind in tof_cloud.POINT_FIELDS]
        m.is_bigendian = False
        m.point_step = tof_cloud.POINT_STEP
        m.row_step = m.point_step * len(pts)
        m.data = tof_cloud.pack_points(pts)
        m.is_dense = True
        self.pub_tof.publish(m)

    def _on_cmd_vel(self, msg: Twist):
        self._last_cmd = time.monotonic()
        self._moving = bool(msg.linear.x or msg.angular.z)
        self.rover.drive(msg.linear.x, msg.angular.z)

    def _watchdog(self):
        if self._moving and time.monotonic() - self._last_cmd > self.cmd_timeout:
            self._moving = False
            self.rover.stop()
        if (self.fast_baud or self.imu_stream_ms) and time.monotonic() - self._last_rx > 2.0:
            self._last_rx = time.monotonic()
            self.get_logger().warn("no frames from the board for 2 s: setting the serial link up again")
            self._setup_link()

    def _on_feedback(self, msg: dict):
        self.pub_raw.publish(String(data=json.dumps(msg)))
        t = msg.get("T")
        if t is not None:
            self._last_rx = time.monotonic()
        if t == 1001 and self.pub_tof is not None:          # each new ToF reading rides once in a T:1001
            tof = msg.get("tof")
            if isinstance(tof, dict) and isinstance(tof.get("d"), list) and len(tof["d"]) == 64:
                self._publish_tof(tof["d"])
        if t == 1001 and "v" in msg:
            b = BatteryState()
            b.header.stamp = self.get_clock().now().to_msg()
            b.voltage = float(msg["v"])
            b.power_supply_technology = BatteryState.POWER_SUPPLY_TECHNOLOGY_LION
            b.present = True
            self.pub_bat.publish(b)
        elif t == 1002:
            m = Imu()
            m.header.stamp = self.get_clock().now().to_msg()
            m.header.frame_id = self.imu_frame
            if self.publish_orientation and all(k in msg for k in ("r", "p", "y")):
                d = math.radians
                x, y, z, w = euler_to_quat(d(msg["r"]), d(msg["p"]), d(msg["y"]))
                m.orientation.x, m.orientation.y, m.orientation.z, m.orientation.w = x, y, z, w
                m.orientation_covariance = [0.01, 0, 0, 0, 0.01, 0, 0, 0, 0.5]  # yaw is poor (community)
            else:
                m.orientation_covariance[0] = -1.0
            m.angular_velocity.x = msg.get("gx", 0.0) * self.gyro_scale
            m.angular_velocity.y = msg.get("gy", 0.0) * self.gyro_scale
            m.angular_velocity.z = msg.get("gz", 0.0) * self.gyro_scale
            m.linear_acceleration.x = msg.get("ax", 0.0) * self.accel_scale
            m.linear_acceleration.y = msg.get("ay", 0.0) * self.accel_scale
            m.linear_acceleration.z = msg.get("az", 0.0) * self.accel_scale
            self.pub_imu.publish(m)

    def destroy_node(self):
        if self.tof_stream_ms:
            self.rover.send(c.sensor_stream(tof=0))         # leave the poller as a freshly booted board has it
        self.rover.close()
        super().destroy_node()


def main():
    rclpy.init()
    node = WaveRoverNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
