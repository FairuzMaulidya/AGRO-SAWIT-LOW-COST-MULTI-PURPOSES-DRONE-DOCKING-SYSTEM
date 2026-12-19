# Raspberry Pi - Drone Docking System

This directory contains the Raspberry Pi implementation
for the AGRO-SAWIT Drone Docking System.

## Components

### 1. Inspection Fetcher
- cv_client.py
- django_client.py
- main.py
- storage.py
- test_storage.py

Retrieves computer vision inspection data and synchronizes
inspection records with the Django backend.

### 2. ROS 2 Nodes
Contains the drone_docking_nodes ROS 2 package.

Modules:
- Environment Subscriber
- Dock Search Subscriber
- LoRa Subscriber
- Sync Service
- Local SQLite Storage
- Message Utilities

### 3. CV Synchronization
sync_all_cv_to_django.py

Synchronizes inspection data from the CV API to Django.

## Configuration

Required environment variables may include:

- CV_API_BASE_URL
- CV_API_KEY
- DJANGO_API_BASE_URL
- DJANGO_DEVICE_KEY

Never commit API keys, passwords, or local database files.

## Requirements

- Ubuntu
- ROS 2 Jazzy
- Python 3
- Django REST API connectivity
