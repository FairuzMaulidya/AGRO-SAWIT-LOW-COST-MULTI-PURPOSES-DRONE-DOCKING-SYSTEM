from setuptools import find_packages, setup

package_name = 'environmental_monitoring'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='vboxuser',
    maintainer_email='user@example.com',
    description='Environmental Monitoring for Agro Sawit Low Cost Docking System',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'environmental_monitoring = environmental_monitoring.environmental_monitoring_node:main', 
            'esp32_http_bridge = environmental_monitoring.esp32_http_bridge:main',
        ],
    },
)
