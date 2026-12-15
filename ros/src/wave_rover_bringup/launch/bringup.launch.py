import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    drv = os.path.join(get_package_share_directory("wave_rover_driver"), "launch", "driver.launch.py")
    desc = os.path.join(get_package_share_directory("wave_rover_description"), "launch", "description.launch.py")
    return LaunchDescription([
        DeclareLaunchArgument("port", default_value="/dev/serial0"),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(desc)),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(drv),
                                 launch_arguments={"port": LaunchConfiguration("port")}.items()),
    ])
