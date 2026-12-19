export type PageId = 'overview' | 'inspection-results';

export interface KpiItem {
  id: string;
  label: string;
  value: string;
  note: string;
}

export interface HourlyTrendBar {
  hour: string;
  visualHeightPx: number;
  isCurrent?: boolean;
}

export interface EnvironmentalReading {
  label: string;
  value: string;
}

export interface ReturnRule {
  metric: string;
  condition: string;
  action: string;
}

export interface DockNodeStatus {
  id: string;
  status: 'FULL' | 'AVAILABLE' | 'LOCAL' | 'UNKNOWN';
}

export interface InspectionAnalysisField {
  label: string;
  value: string;
  tone?: 'default' | 'green';
}

export interface InspectionRecordRow {
  id: string;
  capturedAt: string;
  dateFilterKey: string;
  dock: string;
  flower: string;
  health: 'Healthy' | 'Review';
  maturity: string;
  pest: 'None' | 'Detected';
  status: 'Completed';
}

export interface DashboardData {
  sidebar: {
    brandTitle: string;
    brandSubtitle: string;
    workspaceLabel: string;
    navItems: Array<{ id: PageId; label: string }>;
    systemStatusLabel: string;
    systemStatusText: string;
    versionText: string;
  };

  header: {
    title: string;
    description: string;
    badgeLabel: string;
    dateLabel: string;
  };

  kpis: KpiItem[];

  environmental: {
    title: string;
    badge: string;
    readings: EnvironmentalReading[];
    trendTitle: string;
    hourlyBars: HourlyTrendBar[];
  };

  decision: {
    title: string;
    badge: string;
    statusBadge: string;
    headline: string;
    description: string;
    rulesLabel: string;
    rules: ReturnRule[];
    disclaimer: string;
  };

  dockSearching: {
    title: string;
    badge: string;
    dockId: string;
    markerLabel: string;
    statusBadge: string;
    confidenceLabel: string;
    confidencePercent: number;
    footnote: string;
  };

  lora: {
    title: string;
    statusBadge: string;
    totalCountLabel: string;
    totalCaption: string;
    docks: DockNodeStatus[];
  };

  charging: {
    title: string;
    badge: string;
    batteryPercent: number;
    statusLabel: string;
    durationText: string;
    batteryBeforeText: string;
  };

  inspection: {
    title: string;
    badge: string;
    inspectionId: string;
    metadata: string;
    mediaCaption: string;
    results: string[];
  };

  inspectionPage: {
    header: {
      title: string;
      description: string;
      badgeLabel: string;
      dateLabel: string;
    };

    kpis: KpiItem[];

    toolbar: {
      title: string;
      defaultDateLabel: string;
      dockOptions: string[];
      searchPlaceholder: string;
    };

    latestSection: {
      title: string;
      badge: string;
      resultsHeading: string;
      defaultFields: InspectionAnalysisField[];
    };

    recordsSection: {
      title: string;
      sampleBadgeText: string;
      records: InspectionRecordRow[];
    };
  };
}

/**
 * Shared demo telemetry and AI inspection data payload
 * linking Overview and Hasil Inspeksi.
 */
export const demoDashboardData: DashboardData = {
  sidebar: {
    brandTitle: 'DOCKING SYSTEM',
    brandSubtitle: 'Operations console',
    workspaceLabel: 'WORKSPACE',
    navItems: [
      { id: 'overview', label: 'Overview' },
      { id: 'inspection-results', label: 'Hasil Inspeksi' },
    ],
    systemStatusLabel: 'SYSTEM STATUS',
    systemStatusText: 'All services active',
    versionText: 'DRONE DOCKING SYSTEM · V1.0',
  },

  header: {
    title: 'Overview',
    description:
      'Operational status and telemetry monitoring for the drone docking system.',
    badgeLabel: 'DEMO DATA',
    dateLabel: '02 DEC 2026',
  },

  kpis: [
    {
      id: 'temperature',
      label: 'TEMPERATURE',
      value: '31°C',
      note: 'Humidity 75% · Normal',
    },
    {
      id: 'light-intensity',
      label: 'LIGHT INTENSITY',
      value: '300 lux',
      note: 'Ambient light · Normal',
    },
    {
      id: 'drone-battery',
      label: 'DRONE BATTERY',
      value: '65%',
      note: 'Charging · Dummy',
    },
    {
      id: 'inspections-today',
      label: 'INSPECTIONS TODAY',
      value: '04',
      note: 'AI records · Demo',
    },
  ],

  environmental: {
    title: 'Environmental Monitoring',
    badge: 'TELEMETRY',
    readings: [
      { label: 'Temperature', value: '31°C' },
      { label: 'Humidity', value: '75%' },
      { label: 'Light intensity', value: '300 lux' },
    ],
    trendTitle: 'Temperature trend · hourly',
    hourlyBars: [
      { hour: '08', visualHeightPx: 42 },
      { hour: '09', visualHeightPx: 52 },
      { hour: '10', visualHeightPx: 46 },
      { hour: '11', visualHeightPx: 65 },
      { hour: '12', visualHeightPx: 56 },
      { hour: '13', visualHeightPx: 78 },
      { hour: '14', visualHeightPx: 63 },
      { hour: '15', visualHeightPx: 88, isCurrent: true },
    ],
  },

  decision: {
    title: 'Intelligent Decision',
    badge: 'RULE ENGINE',
    statusBadge: 'SAFE TO FLY',
    headline: 'Drone can continue the mission.',
    description:
      'Current environment readings are within the illustrative operating range.',
    rulesLabel: 'EXAMPLE RETURN-TO-DOCK RULES',
    rules: [
      {
        metric: 'Temperature',
        condition: '> 35°C',
        action: 'Return to dock',
      },
      {
        metric: 'Light intensity',
        condition: '< 100 lux',
        action: 'Return to dock',
      },
    ],
    disclaimer:
      'Illustrative thresholds. Validate before real flight operations.',
  },

  dockSearching: {
    title: 'Dock Searching',
    badge: 'VISION',
    dockId: 'DOCK-001',
    markerLabel: 'Blue marker',
    statusBadge: 'DETECTED',
    confidenceLabel: 'Detection confidence',
    confidencePercent: 96,
    footnote: 'Successful detection · Simulated event',
  },

  lora: {
    title: 'LoRa Communication',
    statusBadge: 'CONNECTED',
    totalCountLabel: '3 Docks',
    totalCaption: 'Total Dock',
    docks: [
      { id: 'dock-001', status: 'FULL' },
      { id: 'dock-002', status: 'AVAILABLE' },
      { id: 'dock-003', status: 'FULL' },
    ],
  },

  charging: {
    title: 'Charging Status',
    badge: 'DUMMY DATA',
    batteryPercent: 65,
    statusLabel: 'CHARGING',
    durationText: 'Duration · 12 min',
    batteryBeforeText: 'Battery before · 42%',
  },

  inspection: {
    title: 'Latest Inspection',
    badge: 'AI RESULT',
    inspectionId: 'INS-001',
    metadata: 'DOCK-001 · 02 Dec 2026',
    mediaCaption: 'Sample media image',
    results: [
      'Flower detected · Healthy',
      'Ripe · No pest detected',
    ],
  },

  inspectionPage: {
    header: {
      title: 'Hasil Inspeksi',
      description: 'AI inspection records for oil palm monitoring',
      badgeLabel: 'DEMO DATA',
      dateLabel: '02 DEC 2026',
    },

    kpis: [
      {
        id: 'total-inspections',
        label: 'TOTAL INSPECTIONS',
        value: '24',
        note: 'Records · Demo',
      },
      {
        id: 'flower-detected',
        label: 'FLOWER DETECTED',
        value: '18',
        note: 'Positive findings · Demo',
      },
      {
        id: 'health-alerts',
        label: 'HEALTH ALERTS',
        value: '03',
        note: 'Needs review · Demo',
      },
      {
        id: 'pest-alerts',
        label: 'PEST ALERTS',
        value: '02',
        note: 'Positive findings · Demo',
      },
    ],

    toolbar: {
      title: 'Inspection records',
      defaultDateLabel: 'All dates',
      dockOptions: [
        'All docking stations',
        'DOCK-001',
        'DOCK-002',
        'DOCK-003',
      ],
      searchPlaceholder: 'Search inspection ID',
    },

    latestSection: {
      title: 'Latest Inspection',
      badge: 'COMPLETED',
      resultsHeading: 'AI ANALYSIS RESULTS',
      defaultFields: [
        { label: 'FLOWER', value: 'Detected', tone: 'default' },
        { label: 'PLANT HEALTH', value: 'Healthy', tone: 'green' },
        { label: 'MATURITY', value: 'Ripe', tone: 'default' },
        { label: 'PEST', value: 'Not detected', tone: 'green' },
      ],
    },

    recordsSection: {
      title: 'All Inspection Records',
      sampleBadgeText: '4 SAMPLE RECORDS',
      records: [
        {
          id: 'INS-024',
          capturedAt: '02 Dec · 10:18',
          dateFilterKey: '02 Dec 2026',
          dock: 'DOCK-001',
          flower: 'Detected',
          health: 'Healthy',
          maturity: 'Ripe',
          pest: 'None',
          status: 'Completed',
        },
        {
          id: 'INS-023',
          capturedAt: '02 Dec · 09:42',
          dateFilterKey: '02 Dec 2026',
          dock: 'DOCK-001',
          flower: 'Detected',
          health: 'Review',
          maturity: 'Unripe',
          pest: 'Detected',
          status: 'Completed',
        },
        {
          id: 'INS-022',
          capturedAt: '01 Dec · 15:30',
          dateFilterKey: '01 Dec 2026',
          dock: 'DOCK-002',
          flower: 'Not found',
          health: 'Healthy',
          maturity: 'Ripe',
          pest: 'None',
          status: 'Completed',
        },
        {
          id: 'INS-021',
          capturedAt: '01 Dec · 14:05',
          dateFilterKey: '01 Dec 2026',
          dock: 'DOCK-001',
          flower: 'Detected',
          health: 'Healthy',
          maturity: 'Near ripe',
          pest: 'None',
          status: 'Completed',
        },
      ],
    },
  },
};
