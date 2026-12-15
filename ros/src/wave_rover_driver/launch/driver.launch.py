import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    cfg = os.path.join(get_package_share_directory("wave_rover_driver"), "config", "driver.yaml")
    return LaunchDescription([
        DeclareLaunchArgument("port", default_value="/dev/ttyUSB0"),
        Node(package="wave_rover_driver", executable="wave_rover_node", name="wave_rover",
             parameters=[cfg, {"port": LaunchConfiguration("port")}], output="screen"),
    ])
