
from setuptools import find_packages, setup

package_name = 'drone_docking_nodes'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        (
            'share/ament_index/resource_index/packages',
            ['resource/' + package_name]
        ),
        (
            'share/' + package_name,
            ['package.xml']
        ),
    ],
    install_requires=[
        'setuptools',
        'httpx'
    ],
    zip_safe=True,
    maintainer='fairuz',
    maintainer_email='fairuz@todo.todo',
    description='Drone Docking ROS 2 Nodes',
    license='Apache-2.0',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'dummy_publisher = drone_docking_nodes.dummy_publisher:main',
            'environment_subscriber = drone_docking_nodes.environment_subscriber:main',
            'lora_subscriber = drone_docking_nodes.lora_subscriber:main',
            'dock_search_subscriber = drone_docking_nodes.dock_search_subscriber:main',
            'sync_service = drone_docking_nodes.sync_service:main',
        ],
    },
)
