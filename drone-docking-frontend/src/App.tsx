import { useEffect, useState } from 'react';
import { LandingPage } from './components/LandingPage';
import { AuthComingSoon } from './components/AuthComingSoon';
import { ChargingStatusCard } from './components/ChargingStatusCard';
import { DockSearchingCard } from './components/DockSearchingCard';
import { EnvironmentalMonitoringCard } from './components/EnvironmentalMonitoringCard';
import { InspectionResultsPage } from './components/InspectionResultsPage';
import { IntelligentDecisionCard } from './components/IntelligentDecisionCard';
import { KpiRow } from './components/KpiRow';
import { LatestInspectionCard } from './components/LatestInspectionCard';
import { LoRaCommunicationCard } from './components/LoRaCommunicationCard';
import { PageHeader } from './components/PageHeader';
import { Sidebar } from './components/Sidebar';

import {
  demoDashboardData,
  type DashboardData,
  type PageId,
} from './data/dashboardData';

import {
  getEnvironmentReadings,
  getLoraTelemetry,
  getDockSearchResults,
  getInspections,
  type Inspection,
  type TelemetryApiRecord,
  type TelemetryRecord,
} from './services/api';

import {
  clearAuthToken,
  getAuthToken,
  getCurrentUser,
  logoutAccount,
  type AuthUser,
} from './services/auth';

interface AppProps {
  data?: DashboardData;
}

type PublicRoute = 'landing' | 'login' | 'register';
type PublicPage = PublicRoute | null;
type AuthStatus = 'checking' | 'authenticated' | 'unauthenticated';

function getPageFromHash(): PageId {
  return window.location.hash === '#hasil-inspeksi'
    ? 'inspection-results'
    : 'overview';
}

function getPublicPageFromHash(): PublicPage {
  const hash = window.location.hash;

  if (hash === '#login') return 'login';
  if (hash === '#register') return 'register';

  if (hash === '#overview' || hash === '#hasil-inspeksi') {
    return null;
  }

  return 'landing';
}

function toFiniteNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value;
  }

  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }

  return null;
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat('id-ID', {
    maximumFractionDigits: 1,
  }).format(value);
}

function getLatestMetric(
  records: TelemetryRecord[],
  ...keys: string[]
): number | null {
  for (const record of records) {
    for (const key of keys) {
      const value = toFiniteNumber(record.data[key]);

      if (value !== null) {
        return value;
      }
    }
  }

  return null;
}

function normalizeApiRecords<T extends object>(
  records: TelemetryApiRecord<T>[],
): TelemetryRecord[] {
  return records
    .map((record) => ({
      id: record.id,
      event_id: record.event_id ?? null,
      station: record.station,
      station_id: record.station_id,
      module: record.module,
      data: record.data as Record<string, unknown>,
      recorded_at: record.recorded_at,
      received_at: record.received_at,
    }))
    .sort(
      (a, b) =>
        new Date(b.recorded_at).getTime() -
        new Date(a.recorded_at).getTime(),
    );
}

function formatJakartaTime(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return '--:--';
  }

  return new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Jakarta',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date);
}

function getJakartaDateKey(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';

  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Jakarta',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(date);

  const part = (type: string) =>
    parts.find((item) => item.type === type)?.value ?? '';

  return `${part('year')}-${part('month')}-${part('day')}`;
}

function asObject(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {};
}

function displayStatus(value: unknown, fallback = 'Not detected'): string {
  if (typeof value !== 'string' || !value.trim()) return fallback;

  const normalized = value.trim().toLowerCase().replace(/[_-]+/g, ' ');
  const labels: Record<string, string> = {
    healthy: 'Healthy',
    unhealthy: 'Unhealthy',
    'not detected': 'Not detected',
    detected: 'Detected',
    completed: 'Completed',
    ripe: 'Ripe',
    unripe: 'Unripe',
    'partially ripe': 'Partially ripe',
  };

  return labels[normalized] ?? normalized.replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function buildLatestInspectionCardData(
  fallback: DashboardData['inspection'],
  inspection: Inspection | null,
  hasLoaded: boolean,
): DashboardData['inspection'] & { imageUrl?: string | null } {
  if (!hasLoaded) return fallback;

  if (!inspection) {
    return {
      ...fallback,
      badge: 'NO INSPECTION DATA',
      inspectionId: 'No inspection records',
      metadata: 'Django API · No records returned',
      mediaCaption: 'No inspection photo available',
      imageUrl: null,
      results: ['No inspection data available yet.'],
    };
  }

  const raw = asObject(inspection.analysis_result);
  // CV payload stores its summary under analysis_result.analysis_result.
  const summary = asObject(raw.analysis_result);
  const tasks = asObject(raw.tasks);

  const palmTask = asObject(tasks.palm_health);
  const palmSummary = asObject(palmTask.summary);
  const diseaseTask = asObject(tasks.disease);
  const diseaseSummary = asObject(diseaseTask.summary);

  const palmHealth = displayStatus(palmSummary.health_status, 'No palm-health result');
  const palmCount =
    typeof palmSummary.total_objects === 'number'
      ? palmSummary.total_objects
      : 0;

  const fruitHealth = asObject(summary.fruit_health);
  const diseaseCount =
    typeof diseaseSummary.disease_indication_count === 'number'
      ? diseaseSummary.disease_indication_count
      : Array.isArray(summary.diseases)
        ? summary.diseases.length
        : 0;

  const pestCount = Array.isArray(summary.pests) ? summary.pests.length : 0;
  const flower = asObject(summary.flower);
  const maturity = asObject(summary.fruit_maturity);

  const results = [
    `Palm health: ${palmHealth}${palmCount ? ` · ${palmCount} objects` : ''}`,
    `Fruit health: ${displayStatus(fruitHealth.status, 'Not available')}`,
    `Disease: ${diseaseCount > 0 ? `${diseaseCount} finding(s)` : 'No disease detected'}`,
    `Flower: ${displayStatus(flower.status)}`,
    `Pest: ${pestCount > 0 ? `${pestCount} finding(s)` : 'No pest detected'}`,
    `Fruit maturity: ${displayStatus(maturity.status)}`,
  ];

  const timestamp = inspection.captured_at || inspection.created_at;
  const dateLabel = timestamp
    ? new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Asia/Jakarta',
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      }).format(new Date(timestamp))
    : 'Date unavailable';

  return {
    ...fallback,
    badge: 'LIVE API',
    inspectionId: inspection.inspection_id,
    metadata: `${inspection.dock_id || 'Dock not assigned'} · ${dateLabel}`,
    mediaCaption: 'Original inspection image · Django Media',
    imageUrl: inspection.file_url || null,
    results,
  };
}

function buildEnvironmentalData(
  fallback: DashboardData['environmental'],
  records: TelemetryRecord[],
): DashboardData['environmental'] {
  const temperature = getLatestMetric(records, 'temperature');
  const humidity = getLatestMetric(records, 'humidity');
  const lightIntensity = getLatestMetric(
    records,
    'lux',
    'light_intensity',
  );

  const hasEnvironmentalData =
    temperature !== null ||
    humidity !== null ||
    lightIntensity !== null;

  if (!hasEnvironmentalData) {
    return {
      ...fallback,
      badge: 'DEMO DATA',
    };
  }

  const units: Record<string, { key: string; suffix: string }> = {
    Temperature: {
      key: 'temperature',
      suffix: '°C',
    },
    Humidity: {
      key: 'humidity',
      suffix: '%',
    },
    'Light intensity': {
      key: records.some((record) => record.data.lux !== undefined)
        ? 'lux'
        : 'light_intensity',
      suffix: ' lux',
    },
  };

  const readings = fallback.readings.map((reading) => {
    const config = units[reading.label];

    if (!config) return reading;

    const value = getLatestMetric(records, config.key);

    if (value === null) return reading;

    return {
      ...reading,
      value: `${formatNumber(value)}${config.suffix}`,
    };
  });

  const temperatureRecords = records
    .filter(
      (record) =>
        toFiniteNumber(record.data.temperature) !== null,
    )
    .slice(0, 8)
    .reverse();

  const hourlyBars = temperatureRecords.map((record, index) => {
    const value =
      toFiniteNumber(record.data.temperature) ?? 0;

    const normalizedHeight =
      24 + ((value - 20) / 20) * 64;

    const visualHeightPx = Math.round(
      Math.max(24, Math.min(88, normalizedHeight)),
    );

    return {
      hour: formatJakartaTime(record.recorded_at),
      visualHeightPx,
      isCurrent: index === temperatureRecords.length - 1,
    };
  });

  return {
    ...fallback,
    badge: 'API DATA',
    readings,
    trendTitle:
      temperatureRecords.length > 0
        ? 'Temperature history · WIB'
        : fallback.trendTitle,
    hourlyBars:
      hourlyBars.length > 0
        ? hourlyBars
        : fallback.hourlyBars,
  };
}

function buildKpis(
  fallback: DashboardData['kpis'],
  records: TelemetryRecord[],
): DashboardData['kpis'] {
  const temperature = getLatestMetric(records, 'temperature');
  const humidity = getLatestMetric(records, 'humidity');
  const lightIntensity = getLatestMetric(
    records,
    'lux',
    'light_intensity',
  );

  return fallback.map((item) => {
    if (item.id === 'temperature' && temperature !== null) {
      return {
        ...item,
        value: `${formatNumber(temperature)}°C`,
        note:
          humidity !== null
            ? `Humidity ${formatNumber(humidity)}% · API`
            : 'Environmental telemetry · API',
      };
    }

    if (
      item.id === 'light-intensity' &&
      lightIntensity !== null
    ) {
      return {
        ...item,
        value: `${formatNumber(lightIntensity)} lux`,
        note: 'Ambient light · API',
      };
    }

    return item;
  });
}

function buildDecisionData(
  fallback: DashboardData['decision'],
  records: TelemetryRecord[],
): DashboardData['decision'] {
  const latestAssessmentRecord = records.find((record) => {
    const assessment = record.data.flight_assessment;
    return typeof assessment === 'string' || (
      assessment !== null &&
      typeof assessment === 'object' &&
      !Array.isArray(assessment)
    );
  });

  if (!latestAssessmentRecord) {
    return {
      ...fallback,
      statusBadge: 'WAITING FOR ASSESSMENT',
      headline: 'Flight assessment has not been received.',
      description:
        'The dashboard will display the result provided by the flight-assessment module.',
      rulesLabel: 'FLIGHT ASSESSMENT',
      rules: [],
      disclaimer:
        'Flight assessment is provided by the responsible module. This dashboard only displays the received result.',
    };
  }

  const rawAssessment = latestAssessmentRecord.data.flight_assessment;
  const assessmentObject =
    rawAssessment !== null &&
    typeof rawAssessment === 'object' &&
    !Array.isArray(rawAssessment)
      ? rawAssessment as Record<string, unknown>
      : null;

  const rawDecision =
    typeof rawAssessment === 'string'
      ? rawAssessment
      : assessmentObject?.decision;

  if (typeof rawDecision !== 'string' || rawDecision.trim() === '') {
    return {
      ...fallback,
      statusBadge: 'WAITING FOR ASSESSMENT',
      headline: 'Flight assessment is incomplete.',
      description:
        'Environmental data has been received, but no valid flight decision is available yet.',
      rulesLabel: 'FLIGHT ASSESSMENT',
      rules: [],
      disclaimer:
        'The dashboard does not calculate flight-safety decisions.',
    };
  }

  const decision = rawDecision
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, '_');

  const reasons = Array.isArray(assessmentObject?.reasons)
    ? assessmentObject.reasons.filter(
        (reason): reason is string => typeof reason === 'string',
      )
    : [];

  const isSafeToFly = decision === 'safe_to_fly';
  const isReturnToDock = decision === 'return_to_dock';

  const statusBadge = isSafeToFly
    ? 'SAFE TO FLY'
    : isReturnToDock
      ? 'RETURN TO DOCK'
      : decision.replace(/_/g, ' ').toUpperCase();

  const headline = isSafeToFly
    ? 'Flight assessment: safe to fly.'
    : isReturnToDock
      ? 'Flight assessment: return to dock.'
      : 'Flight assessment received.';

  const description = reasons.length > 0
    ? reasons.join(' · ')
    : isSafeToFly
      ? 'The flight-assessment module reports that the drone can proceed.'
      : isReturnToDock
        ? 'The flight-assessment module reports that the drone should return to dock.'
        : `Decision received: ${statusBadge}.`;

  return {
    ...fallback,
    statusBadge,
    headline,
    description,
    rulesLabel: 'ASSESSMENT DETAILS',
    rules: reasons.map((reason, index) => ({
      metric: `Reason ${index + 1}`,
      condition: 'Assessment',
      action: reason,
    })),
    disclaimer:
      'Decision is provided by the flight-assessment module. The dashboard does not calculate or issue flight commands.',
  };
}

function buildDockSearchingData(
  fallback: DashboardData['dockSearching'],
  records: TelemetryRecord[],
): DashboardData['dockSearching'] {
  if (records.length === 0) {
    return {
      ...fallback,
      badge: 'NO DATA',
      dockId: '--',
      markerLabel: 'No marker data',
      statusBadge: 'NO DATA',
      confidencePercent: 0,
      footnote: 'No dock detection telemetry received.',
    };
  }

  const latest = records[0];

  const rawConfidence = toFiniteNumber(
    latest.data.confidence,
  );

  const confidencePercent =
    rawConfidence === null
      ? 0
      : Math.round(
          Math.max(
            0,
            Math.min(
              100,
              rawConfidence <= 1
                ? rawConfidence * 100
                : rawConfidence,
            ),
          ),
        );

  const color =
    typeof latest.data.dock_color === 'string'
      ? latest.data.dock_color
      : 'Unknown';

  const markerLabel =
    color.charAt(0).toUpperCase() +
    color.slice(1) +
    ' marker';

  const detectionStatus =
    typeof latest.data.detection_status === 'string'
      ? latest.data.detection_status
          .replace(/_/g, ' ')
          .toUpperCase()
      : 'UNKNOWN';

  return {
    ...fallback,
    badge: 'API DATA',
    dockId: latest.station_id,
    markerLabel,
    statusBadge: detectionStatus,
    confidencePercent,
    footnote:
      `Detection received · ${formatJakartaTime(latest.recorded_at)} WIB`,
  };
}

function buildLoraData(
  fallback: DashboardData['lora'],
  records: TelemetryRecord[],
): DashboardData['lora'] {
  if (records.length === 0) {
    return {
      ...fallback,
      statusBadge: 'NO DATA',
      totalCountLabel: '0 Docks',
      totalCaption: 'Total Dock',
      docks: [],
    };
  }

  const latestByPeer = new Map<string, TelemetryRecord>();

  for (const record of records) {
    const peerId = record.data.peer_station_id;

    if (
      typeof peerId === 'string' &&
      peerId.trim() !== '' &&
      !latestByPeer.has(peerId)
    ) {
      latestByPeer.set(peerId, record);
    }
  }

  type DockStatus =
    DashboardData['lora']['docks'][number];

  const dockMap = new Map<string, DockStatus>();

  for (const record of records) {
    const localId = record.station_id;

    if (localId && !dockMap.has(localId)) {
      dockMap.set(localId, {
        id: localId.toLowerCase(),
        status: 'LOCAL',
      });
    }
  }

  for (const [peerId, record] of latestByPeer.entries()) {
    const peerFull = record.data.peer_dock_full;

    let peerStatus: DockStatus['status'] = 'UNKNOWN';

    if (typeof peerFull === 'boolean') {
      peerStatus = peerFull ? 'FULL' : 'AVAILABLE';
    }

    dockMap.set(peerId, {
      id: peerId.toLowerCase(),
      status: peerStatus,
    });
  }

  const communicationStatuses = [
    ...latestByPeer.values(),
  ]
    .map((record) =>
      typeof record.data.communication_status === 'string'
        ? record.data.communication_status.toLowerCase()
        : '',
    )
    .filter(Boolean);

  const connectedCount = communicationStatuses.filter(
    (status) => status === 'connected',
  ).length;

  let statusBadge = 'NO DATA';

  if (communicationStatuses.length > 0) {
    if (connectedCount === communicationStatuses.length) {
      statusBadge = 'CONNECTED';
    } else if (connectedCount > 0) {
      statusBadge = 'PARTIAL';
    } else {
      statusBadge = 'DISCONNECTED';
    }
  }

  const docks = [...dockMap.values()].sort(
    (a, b) =>
      a.id.localeCompare(b.id, undefined, {
        numeric: true,
      }),
  );

  return {
    ...fallback,
    statusBadge,
    totalCountLabel: `${docks.length} Docks`,
    totalCaption: 'Total Dock',
    docks,
  };
}

export function App({
  data = demoDashboardData,
}: AppProps) {
  const [activePage, setActivePage] =
    useState<PageId>(getPageFromHash);

  const [publicPage, setPublicPage] =
    useState<PublicPage>(getPublicPageFromHash);

  const [authStatus, setAuthStatus] = useState<AuthStatus>(
    () => getAuthToken() ? 'checking' : 'unauthenticated',
  );

  const [currentUser, setCurrentUser] =
    useState<AuthUser | null>(null);

  const [
    environmentRecordsFromApi,
    setEnvironmentRecordsFromApi,
  ] = useState<TelemetryRecord[] | null>(null);

  const [
    dockDetectionRecordsFromApi,
    setDockDetectionRecordsFromApi,
  ] = useState<TelemetryRecord[] | null>(null);

  const [
    loraRecordsFromApi,
    setLoraRecordsFromApi,
  ] = useState<TelemetryRecord[] | null>(null);

  const [inspectionsFromApi, setInspectionsFromApi] =
    useState<Inspection[] | null>(null);

  useEffect(() => {
    const onHashChange = () => {
      setActivePage(getPageFromHash());
      setPublicPage(getPublicPageFromHash());
    };

    window.addEventListener('hashchange', onHashChange);

    return () => {
      window.removeEventListener('hashchange', onHashChange);
    };
  }, []);

  useEffect(() => {
    let isActive = true;

    const verifySession = async () => {
      const token = getAuthToken();

      if (!token) {
        setAuthStatus('unauthenticated');
        setCurrentUser(null);
        return;
      }

      setAuthStatus('checking');

      try {
        const response = await getCurrentUser();

        if (!isActive) return;

        setCurrentUser(response.user);
        setAuthStatus('authenticated');
      } catch (error) {
        clearAuthToken();

        if (!isActive) return;

        console.warn('Session tidak valid:', error);
        setCurrentUser(null);
        setAuthStatus('unauthenticated');
        setPublicPage('landing');

        if (window.location.hash !== '#landing') {
          window.location.hash = '#landing';
        }
      }
    };

    void verifySession();

    return () => {
      isActive = false;
    };
  }, []);

  useEffect(() => {
    if (
      authStatus === 'unauthenticated' &&
      publicPage === null
    ) {
      setActivePage('overview');
      setPublicPage('landing');

      if (window.location.hash !== '#landing') {
        window.location.hash = '#landing';
      }
    }
  }, [authStatus, publicPage]);

  useEffect(() => {
    if (authStatus !== 'authenticated') return;

    let isActive = true;
    let isFetching = false;

    const loadEnvironmentTelemetry = async () => {
      if (isFetching) return;

      isFetching = true;

      try {
        const apiRecords = await getEnvironmentReadings();

        if (!isActive) return;

        setEnvironmentRecordsFromApi(
          normalizeApiRecords(apiRecords),
        );
      } catch (error) {
        console.error(
          'Gagal mengambil Environment API:',
          error,
        );
      } finally {
        isFetching = false;
      }
    };

    void loadEnvironmentTelemetry();

    const intervalId = window.setInterval(() => {
      void loadEnvironmentTelemetry();
    }, 30_000);

    return () => {
      isActive = false;
      window.clearInterval(intervalId);
    };
  }, [authStatus]);

  useEffect(() => {
    if (authStatus !== 'authenticated') return;

    let isActive = true;
    let isFetching = false;

    const loadDockAndLoraTelemetry = async () => {
      if (isFetching) return;

      isFetching = true;

      try {
        const [dockDetectionApiRecords, loraApiRecords] =
          await Promise.all([
            getDockSearchResults(),
            getLoraTelemetry(),
          ]);

        if (!isActive) return;

        setDockDetectionRecordsFromApi(
          normalizeApiRecords(dockDetectionApiRecords),
        );

        setLoraRecordsFromApi(
          normalizeApiRecords(loraApiRecords),
        );
      } catch (error) {
        console.error(
          'Gagal mengambil Dock Search dan LoRa API:',
          error,
        );
      } finally {
        isFetching = false;
      }
    };

    void loadDockAndLoraTelemetry();

    const intervalId = window.setInterval(() => {
      void loadDockAndLoraTelemetry();
    }, 30_000);

    return () => {
      isActive = false;
      window.clearInterval(intervalId);
    };
  }, [authStatus]);

  useEffect(() => {
    if (authStatus !== 'authenticated') return;

    let isActive = true;
    let isFetching = false;

    const loadInspections = async () => {
      if (isFetching) return;
      isFetching = true;

      try {
        const inspections = await getInspections();
        if (!isActive) return;

        const sorted = [...inspections].sort((a, b) => {
          const dateA = new Date(a.captured_at || a.created_at).getTime();
          const dateB = new Date(b.captured_at || b.created_at).getTime();
          return dateB - dateA;
        });

        setInspectionsFromApi(sorted);
      } catch (error) {
        console.error('Gagal mengambil Inspection API:', error);
      } finally {
        isFetching = false;
      }
    };

    void loadInspections();
    const intervalId = window.setInterval(() => {
      void loadInspections();
    }, 30_000);

    return () => {
      isActive = false;
      window.clearInterval(intervalId);
    };
  }, [authStatus]);

  const handleNavigate = (page: PageId) => {
    if (authStatus !== 'authenticated') {
      handlePublicNavigate('login');
      return;
    }

    setActivePage(page);
    setPublicPage(null);

    const nextHash =
      page === 'inspection-results'
        ? '#hasil-inspeksi'
        : '#overview';

    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
  };

  const handlePublicNavigate = (page: PublicRoute) => {
    setPublicPage(page);

    const nextHash =
      page === 'landing'
        ? '#landing'
        : `#${page}`;

    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
  };

  const handleAuthenticationSuccess = async () => {
    setAuthStatus('checking');

    try {
      const response = await getCurrentUser();

      setCurrentUser(response.user);
      setActivePage('overview');
      setPublicPage(null);
      setAuthStatus('authenticated');

      if (window.location.hash !== '#overview') {
        window.location.hash = '#overview';
      }
    } catch (error) {
      clearAuthToken();
      setCurrentUser(null);
      setAuthStatus('unauthenticated');
      setPublicPage('login');

      if (window.location.hash !== '#login') {
        window.location.hash = '#login';
      }

      console.error('Gagal memverifikasi login:', error);
    }
  };

  const handleLogout = async () => {
    setAuthStatus('checking');

    try {
      await logoutAccount();
    } catch (error) {
      console.error('Logout server gagal:', error);
    } finally {
      clearAuthToken();
      setCurrentUser(null);
      setActivePage('overview');
      setAuthStatus('unauthenticated');
      setPublicPage('landing');

      if (window.location.hash !== '#landing') {
        window.location.hash = '#landing';
      }
    }
  };

  const environmentRecords =
    environmentRecordsFromApi ?? [];

  const dockDetectionRecords =
    dockDetectionRecordsFromApi ?? [];

  const loraRecords =
    loraRecordsFromApi ?? [];

  const environmentalData = buildEnvironmentalData(
    data.environmental,
    environmentRecords,
  );

  const todayKey = getJakartaDateKey(new Date().toISOString());
  const inspectionsToday = (inspectionsFromApi ?? []).filter((inspection) => {
    const timestamp = inspection.captured_at || inspection.created_at;
    return Boolean(timestamp) && getJakartaDateKey(timestamp) === todayKey;
  }).length;

  const kpiItems = buildKpis(
    data.kpis,
    environmentRecords,
  ).map((item) => {
    if (item.id === 'inspections-today') {
      return {
        ...item,
        value: inspectionsFromApi === null
          ? '--'
          : String(inspectionsToday).padStart(2, '0'),
        note: inspectionsFromApi === null
          ? 'Loading inspection API...'
          : `Inspection records today · Django API`,
      };
    }
    return item;
  });

  const overviewHeader = {
    ...data.header,
    badgeLabel: inspectionsFromApi === null ? 'LOADING API' : 'LIVE API',
    dateLabel: new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Jakarta',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    }).format(new Date()).toUpperCase(),
  };

  const latestInspectionData = buildLatestInspectionCardData(
    data.inspection,
    inspectionsFromApi?.[0] ?? null,
    inspectionsFromApi !== null,
  );

  const decisionData = buildDecisionData(
    data.decision,
    environmentRecords,
  );

  const dockSearchingData =
    dockDetectionRecordsFromApi === null
      ? data.dockSearching
      : buildDockSearchingData(
          data.dockSearching,
          dockDetectionRecords,
        );

  const loraData =
    loraRecordsFromApi === null
      ? data.lora
      : buildLoraData(
          data.lora,
          loraRecords,
        );

  if (publicPage === 'landing') {
    return (
      <LandingPage
        onLogin={() => handlePublicNavigate('login')}
        onRegister={() => handlePublicNavigate('register')}
      />
    );
  }

  if (
    publicPage === 'login' ||
    publicPage === 'register'
  ) {
    return (
      <AuthComingSoon
        page={publicPage}
        onBack={() => handlePublicNavigate('landing')}
        onPreviewDashboard={handleAuthenticationSuccess}
      />
    );
  }

  if (authStatus === 'checking') {
    return (
      <main className="lp-auth-screen">
        <section className="lp-auth-card">
          <div className="lp-brand">
            <span className="lp-brand-mark">
              <span aria-hidden="true">✦</span>
            </span>

            <span className="lp-brand-copy">
              <strong>DOCKING SYSTEM</strong>
              <small>Drone Inspection Platform</small>
            </span>
          </div>

          <p style={{ marginTop: 28, color: '#647894' }}>
            Verifying your session...
          </p>
        </section>
      </main>
    );
  }

  if (authStatus !== 'authenticated' || !currentUser) {
    return (
      <LandingPage
        onLogin={() => handlePublicNavigate('login')}
        onRegister={() => handlePublicNavigate('register')}
      />
    );
  }

  return (
    <div className="dashboard-shell">
      <Sidebar
        data={data.sidebar}
        activePage={activePage}
        onNavigate={handleNavigate}
        onLogout={handleLogout}
        user={currentUser}
      />

      <main className="main-content">
        {activePage === 'overview' ? (
          <div className="content-stack">
            <PageHeader data={overviewHeader} />

            <KpiRow items={kpiItems} />

            <div className="row-two-col row-two-col--environmental">
              <EnvironmentalMonitoringCard
                data={environmentalData}
              />

              <IntelligentDecisionCard
                data={decisionData}
              />
            </div>

            <div className="row-two-col row-two-col--dock">
              <DockSearchingCard
                data={dockSearchingData}
              />

              <LoRaCommunicationCard
                data={loraData}
              />
            </div>

            <div className="row-two-col row-two-col--summary">
              <ChargingStatusCard
                data={data.charging}
              />

              <LatestInspectionCard
                data={latestInspectionData}
                onOpenInspectionPage={() =>
                  handleNavigate('inspection-results')
                }
              />
            </div>
          </div>
        ) : (
          <InspectionResultsPage
            data={data.inspectionPage}
          />
        )}
      </main>
    </div>
  );
}

export default App;
