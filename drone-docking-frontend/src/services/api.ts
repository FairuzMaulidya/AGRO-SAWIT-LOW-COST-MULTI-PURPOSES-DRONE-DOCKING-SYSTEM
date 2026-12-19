
import { getAuthToken } from './auth';

const API_BASE_URL = '/api';

// ==================================================
// DOCKING STATION
// ==================================================

export interface DockingStation {
  id: number;
  station_id: string;
  station_name: string;
  location: string;
  marker_color: string;
  status: string;
  created_at: string;
  updated_at: string;
}

// ==================================================
// DRONE
// ==================================================

export interface Drone {
  id: number;
  drone_id: string;
  drone_name: string;
  status: string;
  created_at: string;
  updated_at: string;
}

// ==================================================
// TELEMETRY
// ==================================================

export interface TelemetryRecord {
  id: number;
  event_id: string | null;
  station: string;
  station_id: string;
  module: string;
  data: Record<string, unknown>;
  recorded_at: string;
  received_at: string;
}

// ==================================================
// FLEXIBLE INSPECTION JSON
// ==================================================

export interface InspectionDetection {
  name: string;
  confidence?: number;
  [key: string]: unknown;
}

export interface InspectionCategoryResult {
  status?: string;
  confidence?: number;
  [key: string]: unknown;
}

export interface InspectionAnalysisResult {
  status?: string;

  diseases?: Array<InspectionDetection | string>;

  flower?: string | InspectionCategoryResult;

  pests?: Array<InspectionDetection | string>;

  fruit_health?: string | InspectionCategoryResult;

  fruit_maturity?: string | InspectionCategoryResult;

  // Memungkinkan kategori atau field baru
  // dari tim Computer Vision.
  [key: string]: unknown;
}

// ==================================================
// INSPECTION
// ==================================================

export interface Inspection {
  id: number;
  inspection_id: string;

  file: string | null;
  file_url: string | null;

  source_type: string;

  drone_id: string | null;
  dock_id: string | null;

  captured_at: string | null;

  analysis_result: InspectionAnalysisResult;

  created_at: string;
  updated_at: string;
}

// ==================================================
// QUERY PARAMS
// ==================================================

type QueryParams = Record<
  string,
  string | number | null | undefined
>;

export interface TelemetryFilters extends QueryParams {
  station_id?: string;
  module?: string;
}

export interface InspectionFilters extends QueryParams {
  drone_id?: string;
  dock_id?: string;
  status?: string;
}

// ==================================================
// TELEMETRY GENERIC RESPONSE
// ==================================================

export interface TelemetryApiRecord<
  T = Record<string, unknown>
> {
  id: number;
  event_id: string;
  station: string;
  station_id: string;
  module: string;
  data: T;
  recorded_at: string;
  received_at: string;
}

// ==================================================
// ENVIRONMENT DATA
// ==================================================

export interface EnvironmentData {
  temperature?: number;
  humidity?: number;
  lux?: number;

  flight_assessment?: {
    decision:
      | 'safe_to_fly'
      | 'return_to_dock'
      | 'hold_flight';

    reasons?: string[];
  };
}

// ==================================================
// LORA DATA
// ==================================================

export interface LoRaData {
  snr?: number;
  rssi?: number;
  peer_dock_full?: boolean;
  delivery_status?: string;
  peer_station_id?: string;
  communication_status?: string;
}

// ==================================================
// DOCK SEARCH DATA
// ==================================================

export interface DockSearchData {
  confidence?: number;
  dock_color?: string;
  detection_status?: string;
}

// ==================================================
// CHARGING DATA
// ==================================================

export interface ChargingData {
  battery_level?: number;
  charging_status?: string;
  landing_status?: string;
}

// ==================================================
// GENERAL API GET
// Mengirim token autentikasi Django
// ==================================================

async function apiGet<T>(
  endpoint: string,
  params?: QueryParams,
): Promise<T> {
  const query = new URLSearchParams();

  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (
        value !== undefined &&
        value !== null &&
        String(value).trim() !== ''
      ) {
        query.append(key, String(value));
      }
    });
  }

  const queryString = query.toString();

  const url = queryString
    ? `${API_BASE_URL}${endpoint}?${queryString}`
    : `${API_BASE_URL}${endpoint}`;

  const token = getAuthToken();

  let response: Response;

  try {
    response = await fetch(url, {
      method: 'GET',
      headers: {
        Accept: 'application/json',
        ...(token
          ? { Authorization: `Token ${token}` }
          : {}),
      },
    });
  } catch {
    throw new Error(
      'Cannot connect to Django server. Make sure the backend is running.',
    );
  }

  if (!response.ok) {
    const errorBody = await response.text();

    let errorMessage = errorBody || response.statusText;

    try {
      const parsed = JSON.parse(errorBody) as {
        detail?: string;
        message?: string;
      };

      errorMessage =
        parsed.detail ||
        parsed.message ||
        errorMessage;
    } catch {
      errorMessage = errorBody || response.statusText;
    }

    throw new Error(
      `API Error ${response.status}: ${errorMessage}`,
    );
  }

  try {
    return (await response.json()) as T;
  } catch {
    throw new Error(
      `Invalid JSON response from ${endpoint}.`,
    );
  }
}

// ==================================================
// API GET LIST
// Mendukung array dan DRF pagination
// ==================================================

async function apiGetList<T>(
  endpoint: string,
  params?: QueryParams,
): Promise<T[]> {
  const response = await apiGet<
    T[] | { results: T[] }
  >(
    endpoint,
    params,
  );

  return Array.isArray(response)
    ? response
    : response.results ?? [];
}

// ==================================================
// DOCKING STATIONS
// ==================================================

export function getDockingStations():
  Promise<DockingStation[]> {
  return apiGetList<DockingStation>(
    '/docking-stations/',
  );
}

// ==================================================
// DRONES
// ==================================================

export function getDrones():
  Promise<Drone[]> {
  return apiGetList<Drone>(
    '/drones/',
  );
}

// ==================================================
// GENERAL TELEMETRY
// ==================================================

export function getTelemetry(
  filters: TelemetryFilters = {},
): Promise<TelemetryRecord[]> {
  return apiGetList<TelemetryRecord>(
    '/telemetry/',
    filters,
  );
}

// ==================================================
// INSPECTIONS
// Mengambil data inspeksi dan hasil AI sekaligus
// ==================================================

export function getInspections(
  filters: InspectionFilters = {},
): Promise<Inspection[]> {
  return apiGetList<Inspection>(
    '/inspections/',
    filters,
  );
}

// ==================================================
// INSPECTION DETAIL
// ==================================================

export function getInspection(
  inspectionId: string,
): Promise<Inspection> {
  return apiGet<Inspection>(
    `/inspections/${encodeURIComponent(inspectionId)}/`,
  );
}

// ==================================================
// UPDATE INSPECTION RESULT
// PATCH analysis_result
// ==================================================

export async function updateInspectionResult(
  inspectionId: string,
  analysisResult: InspectionAnalysisResult,
): Promise<Inspection> {
  const url =
    `${API_BASE_URL}/inspections/` +
    `${encodeURIComponent(inspectionId)}/`;

  const token = getAuthToken();

  let response: Response;

  try {
    response = await fetch(url, {
      method: 'PATCH',

      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        ...(token
          ? { Authorization: `Token ${token}` }
          : {}),
      },

      body: JSON.stringify({
        analysis_result: analysisResult,
      }),
    });
  } catch {
    throw new Error(
      'Cannot connect to Django server.',
    );
  }

  if (!response.ok) {
    const errorBody = await response.text();

    throw new Error(
      `API Error ${response.status}: ${errorBody}`,
    );
  }

  return (await response.json()) as Inspection;
}

// ==================================================
// ENVIRONMENT TELEMETRY
// ==================================================

export function getEnvironmentReadings() {
  return apiGetList<
    TelemetryApiRecord<EnvironmentData>
  >(
    '/telemetry/environment/',
  );
}

// ==================================================
// LORA TELEMETRY
// ==================================================

export function getLoraTelemetry() {
  return apiGetList<
    TelemetryApiRecord<LoRaData>
  >(
    '/telemetry/lora/',
  );
}

// ==================================================
// DOCK SEARCH TELEMETRY
// ==================================================

export function getDockSearchResults() {
  return apiGetList<
    TelemetryApiRecord<DockSearchData>
  >(
    '/telemetry/dock-search/',
  );
}

// ==================================================
// CHARGING TELEMETRY
// ==================================================

export function getChargingTelemetry() {
  return apiGetList<
    TelemetryApiRecord<ChargingData>
  >(
    '/telemetry/charging/',
  );
}
