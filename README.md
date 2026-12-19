# AGRO-SAWIT
## Low-Cost Multi-Purposes Drone Docking System

AGRO-SAWIT is a web-based monitoring and operational management platform designed to support oil palm plantation operations through drone docking station monitoring, environmental telemetry, and intelligent inspection results.

This repository contains the **Frontend and Backend applications** developed as part of the AGRO-SAWIT Capstone Project by the Informatics Engineering Program, Faculty of Industrial Technology, Universitas Trisakti.

---

## 1. Project Overview

AGRO-SAWIT provides a centralized dashboard for monitoring operational information collected from different system modules.

The web application consists of two main components:

- **Frontend:** Displays operational data through an interactive web dashboard.
- **Backend:** Manages application data, provides REST API services, and stores operational records.

### Main Dashboard Features

**Overview**
- Environmental monitoring.
- Intelligent flight assessment.
- Dock Search monitoring information.
- LoRa communication status.
- Charging status.

**Inspection Results**
- Inspection images and records.
- Flower detection results.
- Plant health classification.
- Fruit maturity classification.
- Pest detection results.
- Inspection search and filtering.

The dashboard is designed for monitoring and information presentation, not direct drone flight control.

---

## 2. System Architecture

The application uses a frontend-backend architecture in which the React frontend communicates with the Django backend through REST API endpoints.

```text
          FRONTEND
       React + TypeScript
             |
             | HTTP / REST API
             |
          BACKEND
    Django REST Framework
             |
             |
          DATABASE
        PostgreSQL 17
```

External data sources, including Raspberry Pi telemetry synchronization and the Smart Inspector service, provide operational information to the backend.

---

## 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend Framework | React |
| Programming Language | TypeScript |
| Frontend Build Tool | Vite |
| Backend Framework | Django 5.2 |
| REST API | Django REST Framework |
| Database | PostgreSQL 17 |
| Database Driver | Psycopg 3 |
| Backend Language | Python |
| Inspection Service | FastAPI |

---

## 4. Backend Documentation

The backend is developed using Django and Django REST Framework.

### Backend Responsibilities

- Manage docking station information.
- Manage drone information.
- Receive and store telemetry records.
- Manage inspection metadata and image files.
- Provide REST API endpoints for frontend integration.
- Support data synchronization from Raspberry Pi.
- Store centralized operational data in PostgreSQL.

### Database Models

The backend uses the following main models:

**DockingStation**

Stores docking station identification and operational information.

**Drone**

Stores drone identification and related operational information.

**Telemetry**

Stores telemetry records received from different system modules.

Main attributes:
- `event_id`
- `station`
- `module`
- `data`
- `recorded_at`
- `received_at`

The `data` field uses Django JSONField to support flexible telemetry payloads.

**Inspection**

Stores inspection records and AI analysis information.

Main attributes:
- `inspection_id`
- `image`
- `source_type`
- `drone`
- `docking_station`
- `captured_at`
- `analysis_result`

Inspection images are managed through Django media storage.

### REST API Endpoints

| Module | Endpoint | Description |
|---|---|---|
| Docking Station | `/api/docking-stations/` | Docking station records |
| Drone | `/api/drones/` | Drone records |
| Environment | `/api/telemetry/environment/` | Environmental telemetry |
| LoRa | `/api/telemetry/lora/` | LoRa telemetry |
| Dock Search | `/api/telemetry/dock-search/` | Dock Search telemetry |
| General Telemetry | `/api/telemetry/` | General telemetry access and filtering |
| Inspection | `/api/inspections/` | Inspection records and images |

The general telemetry endpoint supports filtering by station identification and module.

Example:

```text
/api/telemetry/?station_id=DOCK-001
/api/telemetry/?module=environment
```

---

## 5. Frontend Documentation

The frontend is developed using React, TypeScript, and Vite.

### Frontend Responsibilities

- Display operational monitoring information.
- Retrieve telemetry data from the backend API.
- Display docking station and drone information.
- Present environmental monitoring results.
- Display inspection images and AI analysis results.
- Provide inspection search and filtering features.

### Dashboard Pages

**Overview Dashboard**

Displays operational information, including:
- Environmental conditions.
- Intelligent flight assessment.
- Dock Search information.
- LoRa communication status.
- Charging status.

**Inspection Results**

Displays inspection information, including:
- Inspection images.
- Flower detection.
- Plant health classification.
- Fruit maturity classification.
- Pest detection.

---

## 6. Backend and Frontend Integration

The frontend retrieves application data through the Django REST API.

The general data flow is:

```text
        React Frontend
              |
              v
       Django REST API
              |
              v
       Backend Processing
              |
              v
          PostgreSQL
              |
              v
       API Response (JSON)
              |
              v
        React Dashboard
```

The backend also receives data from external system components.

**Telemetry Integration**

```text
ROS 2 / System Modules
          |
          v
     Raspberry Pi
          |
    Local SQLite
          |
  Telemetry Sync Service
          |
          v
    Django REST API
          |
          v
      PostgreSQL
```

**Inspection Integration**

```text
Smart Inspector (FastAPI)
          |
          v
    Inspection Fetcher
          |
          v
     Django REST API
          |
          v
 PostgreSQL + Media Storage
          |
          v
     React Dashboard
```

---

## 7. Installation and Setup

### Prerequisites

Make sure the development environment has:

- Python 3.12 or compatible version.
- Node.js and npm.
- PostgreSQL 17.
- Git.

### 7.1 Clone Repository

```bash
git clone https://github.com/FairuzMaulidya/AGRO-SAWIT-LOW-COST-MULTI-PURPOSES-DRONE-DOCKING-SYSTEM.git
cd AGRO-SAWIT-LOW-COST-MULTI-PURPOSES-DRONE-DOCKING-SYSTEM
```

### 7.2 Backend Setup

Open a terminal and navigate to the backend directory.

```powershell
cd drone-docking-backend
```

Create a virtual environment:

```powershell
py -3.12 -m venv .venv
```

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Create a PostgreSQL database named:

```text
drone_docking_db
```

Configure the database connection using the environment variables expected by the Django settings.

Example configuration values:

```env
DB_NAME=drone_docking_db
DB_USER=postgres
DB_HOST=127.0.0.1
DB_PORT=5434
DB_PASSWORD=your_local_password
```

**Note:** These are example variable names and values. Use the actual variable names read by your Django settings. Never commit real credentials.

Run Django checks:

```powershell
python manage.py check
```

Apply database migrations:

```powershell
python manage.py migrate
```

Start the backend server:

```powershell
python manage.py runserver 127.0.0.1:8000
```

Backend development address:

```text
http://127.0.0.1:8000
```

### 7.3 Frontend Setup

Open another terminal and navigate to the frontend directory from the repository root.

```powershell
cd drone-docking-frontend
```

Install frontend dependencies:

```powershell
npm install
```

Configure the frontend API base URL if the application uses an environment variable for API configuration. The value should point to the running Django backend.

Example:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Use the variable name expected by the existing frontend source code.

Start the frontend development server:

```powershell
npm run dev
```

Open the local address displayed by Vite in the terminal.

---

## 8. Development Status

| Component | Status |
|---|---|
| Django REST Backend | Implemented |
| PostgreSQL Integration | Implemented |
| Docking Station API | Implemented |
| Drone API | Implemented |
| Telemetry API | Implemented |
| Environmental Telemetry | Integrated and tested |
| Dock Search Telemetry | Integrated and tested |
| Inspection API | Implemented |
| React Dashboard | Implemented |
| Inspection Results Interface | Implemented |
| LoRa Physical Integration | Not yet validated |
| Wireless Charging | Conceptual design; physical testing not completed |

Some dashboard panels, including LoRa communication and charging status, may use demonstration data. Their display does not indicate completed physical integration.

---

## 9. Security and Configuration

- Do not commit database passwords, API keys, or Django secret keys.
- Keep `.env` files out of version control.
- Use environment variables for sensitive configuration.
- Do not include local virtual environments or `node_modules` in the repository.
- Keep database backups in a separate private backup location.
- Configure the database and API connection according to the local development environment.

---

## 10. Project Information

**Project:** AGRO-SAWIT — Low-Cost Multi-Purposes Drone Docking System

**Program:** Informatics Engineering

**Faculty:** Faculty of Industrial Technology

**University:** Universitas Trisakti

**Year:** 2026

**Repository:** [AGRO-SAWIT on GitHub](https://github.com/FairuzMaulidya/AGRO-SAWIT-LOW-COST-MULTI-PURPOSES-DRONE-DOCKING-SYSTEM)

---

**AGRO-SAWIT — Low-Cost Multi-Purposes Drone Docking System**