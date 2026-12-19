import { useEffect, useMemo, useState } from 'react';

import type {
  DashboardData,
  InspectionAnalysisField,
  InspectionRecordRow,
} from '../data/dashboardData';

import {
  getDockingStations,
  getInspections,
  type Inspection,
  type InspectionAnalysisResult,
  type InspectionDetection,
} from '../services/api';

import { Badge } from './Badge';
import { Card } from './Card';
import { KpiRow } from './KpiRow';
import { PageHeader } from './PageHeader';


interface InspectionResultsPageProps {
  data: DashboardData['inspectionPage'];
}


interface InspectionDisplayRecord {
  id: string;
  capturedAt: string;
  dateFilterKey: string;
  dock: string;
  drone: string;

  diseases: InspectionDetection[];
  diseasesKnown: boolean;

  flowerStatus: string | null;
  flowerKnown: boolean;

  pests: InspectionDetection[];
  pestsKnown: boolean;

  fruitHealthStatus: string | null;
  fruitHealthKnown: boolean;

  fruitMaturityStatus: string | null;
  fruitMaturityKnown: boolean;

  status: string;

  imageUrl: string | null;

  analysisFields: InspectionAnalysisField[];

  extraFields: InspectionAnalysisField[];

  sortTime: number;
}


interface InspectionApiData {
  inspections: Inspection[];
}


const ALL_DOCKS = 'Semua stasiun docking';

const KNOWN_RESULT_KEYS = new Set([
  'status',
  'diseases',
  'flower',
  'pests',
  'fruit_health',
  'fruit_maturity',
]);


// ==================================================
// OBJECT HELPERS
// ==================================================

function isObject(
  value: unknown,
): value is Record<string, unknown> {
  return (
    typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value)
  );
}


function hasOwnKey(
  object: Record<string, unknown>,
  key: string,
): boolean {
  return Object.prototype.hasOwnProperty.call(
    object,
    key,
  );
}


// ==================================================
// DATE HELPERS
// ==================================================

function parseDate(
  value: string | null | undefined,
): Date | null {
  if (!value) return null;

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? null
    : date;
}


function formatDateKey(date: Date): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'Asia/Jakarta',
  }).format(date);
}


function formatCaptureTime(date: Date): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone: 'Asia/Jakarta',
  })
    .format(date)
    .replace(',', ' ·');
}


// ==================================================
// TEXT HELPERS
// ==================================================

function formatCategoryName(
  value: string,
): string {
  return value
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, (character) =>
      character.toUpperCase(),
    );
}


function normalizeStatus(
  value: unknown,
): string | null {
  let rawValue: unknown = value;

  if (isObject(value)) {
    rawValue = value.status;
  }

  if (
    typeof rawValue !== 'string' ||
    rawValue.trim() === ''
  ) {
    return null;
  }

  return rawValue
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, '_');
}


function formatConfidence(
  confidence: unknown,
): string {
  if (
    typeof confidence !== 'number' ||
    !Number.isFinite(confidence)
  ) {
    return '';
  }

  const percentage =
    confidence >= 0 && confidence <= 1
      ? confidence * 100
      : confidence;

  return `${Math.round(percentage)}%`;
}


function formatUnknownValue(
  value: unknown,
): string {
  if (value === null || value === undefined) {
    return '—';
  }

  if (typeof value === 'string') {
    return value;
  }

  if (
    typeof value === 'number' ||
    typeof value === 'boolean'
  ) {
    return String(value);
  }

  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}


// ==================================================
// DETECTION HELPERS
// ==================================================

function normalizeDetection(
  value: unknown,
): InspectionDetection | null {

  if (typeof value === 'string') {
    const name = value.trim();

    return name
      ? { name }
      : null;
  }

  if (!isObject(value)) {
    return null;
  }

  const possibleNames = [
    value.name,
    value.label,
    value.class,
    value.category,
    value.disease,
    value.pest,
    value.type,
  ];

  const rawName = possibleNames.find(
    (item) =>
      typeof item === 'string' &&
      item.trim() !== '',
  );

  if (typeof rawName !== 'string') {
    return null;
  }

  return {
    ...value,
    name: rawName.trim(),
  } as InspectionDetection;
}


function readDetections(
  value: unknown,
): InspectionDetection[] {

  if (Array.isArray(value)) {
    return value
      .map(normalizeDetection)
      .filter(
        (
          item,
        ): item is InspectionDetection =>
          item !== null,
      );
  }

  if (typeof value === 'string') {
    const detection = normalizeDetection(value);

    return detection
      ? [detection]
      : [];
  }

  if (isObject(value)) {
    const detection = normalizeDetection(value);

    return detection
      ? [detection]
      : [];
  }

  return [];
}


function getDetectionDisplay(
  entries: InspectionDetection[],
  isKnown: boolean,
  status: string,
): string {

  if (status === 'Processing') {
    return 'Menunggu analisis';
  }

  if (status === 'Failed') {
    return 'Analisis gagal';
  }

  if (status !== 'Completed') {
    return 'Belum dianalisis';
  }

  if (!isKnown) {
    return 'Belum tersedia';
  }

  if (entries.length === 0) {
    return 'Tidak terdeteksi';
  }

  return entries
    .map((entry) => entry.name)
    .join(', ');
}


// ==================================================
// ENUM DISPLAY
// ==================================================

function getEnumDisplay(
  value: string | null,
  isKnown: boolean,
  status: string,
  labels: Record<string, string>,
): string {

  if (status === 'Processing') {
    return 'Menunggu analisis';
  }

  if (status === 'Failed') {
    return 'Analisis gagal';
  }

  if (status !== 'Completed') {
    return 'Belum dianalisis';
  }

  if (!isKnown || !value) {
    return 'Belum tersedia';
  }

  return (
    labels[value] ??
    formatCategoryName(value)
  );
}


// ==================================================
// ANALYSIS STATUS
// ==================================================

function getAnalysisStatus(
  result: InspectionAnalysisResult,
): string {
  const payload = result as Record<string, unknown>;
  const summary = isObject(payload.analysis_result)
    ? payload.analysis_result
    : payload;

  const rawStatus =
    payload.overall_status ??
    payload.status ??
    summary.status;

  if (typeof rawStatus === 'string') {
    const value = rawStatus.trim().toLowerCase();

    if (['completed', 'success', 'succeeded', 'done'].includes(value)) {
      return 'Completed';
    }

    if (['processing', 'pending', 'running'].includes(value)) {
      return 'Processing';
    }

    if (['failed', 'error'].includes(value)) {
      return 'Failed';
    }
  }

  const tasks = isObject(payload.tasks) ? Object.values(payload.tasks) : [];
  const taskStatuses = tasks
    .filter(isObject)
    .map((task) => String(task.status ?? task.result_state ?? '').toLowerCase())
    .filter(Boolean);

  if (taskStatuses.length > 0) {
    if (taskStatuses.some((status) => ['failed', 'error'].includes(status))) {
      return 'Failed';
    }

    if (taskStatuses.some((status) => ['processing', 'pending', 'running'].includes(status))) {
      return 'Processing';
    }

    if (taskStatuses.every((status) =>
      ['success', 'succeeded', 'completed', 'no_detection', 'not_detected'].includes(status)
    )) {
      return 'Completed';
    }
  }

  return Object.keys(summary).length > 0 ? 'Completed' : 'No analysis';
}



// ==================================================
// BUILD DETAIL FIELDS
// ==================================================

function buildAnalysisFields(
  status: string,

  diseases: InspectionDetection[],
  diseasesKnown: boolean,

  flowerStatus: string | null,
  flowerKnown: boolean,

  pests: InspectionDetection[],
  pestsKnown: boolean,

  fruitHealthStatus: string | null,
  fruitHealthKnown: boolean,

  fruitMaturityStatus: string | null,
  fruitMaturityKnown: boolean,
): InspectionAnalysisField[] {

  return [
    {
      label: 'PENYAKIT',
      value: getDetectionDisplay(
        diseases,
        diseasesKnown,
        status,
      ),
      tone: 'default',
    },

    {
      label: 'BUNGA',
      value: getEnumDisplay(
        flowerStatus,
        flowerKnown,
        status,
        {
          blooming: 'Mekar',
          not_blooming: 'Belum mekar',
          not_detected: 'Tidak terdeteksi',
          no_detection: 'Tidak terdeteksi',
        },
      ),
      tone:
        flowerStatus === 'blooming'
          ? 'green'
          : 'default',
    },

    {
      label: 'HAMA',
      value: getDetectionDisplay(
        pests,
        pestsKnown,
        status,
      ),
      tone:
        status === 'Completed' &&
        pestsKnown &&
        pests.length === 0
          ? 'green'
          : 'default',
    },

    {
      label: 'KESEHATAN BUAH',
      value: getEnumDisplay(
        fruitHealthStatus,
        fruitHealthKnown,
        status,
        {
          healthy: 'Sehat',
          unhealthy: 'Tidak sehat',
        },
      ),
      tone:
        fruitHealthStatus === 'healthy'
          ? 'green'
          : 'default',
    },

    {
      label: 'KEMATANGAN BUAH',
      value: getEnumDisplay(
        fruitMaturityStatus,
        fruitMaturityKnown,
        status,
        {
          unripe: 'Mentah',
          ripe: 'Matang',
          rotten: 'Busuk',
          not_detected: 'Tidak terdeteksi',
          no_detection: 'Tidak terdeteksi',
        },
      ),
      tone:
        fruitMaturityStatus === 'ripe'
          ? 'green'
          : 'default',
    },
  ];
}


// ==================================================
// ADDITIONAL JSON FIELDS
// Field baru dari tim CV tetap ditampilkan
// ==================================================

function buildExtraFields(
  result: InspectionAnalysisResult,
): InspectionAnalysisField[] {
  const payload = result as Record<string, unknown>;
  const summary = isObject(payload.analysis_result)
    ? payload.analysis_result
    : payload;

  const excluded = new Set([
    ...KNOWN_RESULT_KEYS,
    'tasks',
    'frame',
    'source',
    'status',
    'overall_status',
    'inspection_id',
    'timestamp',
    'image_url',
    'execution',
    'execution_mode',
    'models_total',
    'models_failed',
    'models_succeeded',
    'total_objects_detected',
    'total_execution_time_ms',
    'results',
  ]);

  return Object.entries(summary)
    .filter(([key, value]) =>
      !excluded.has(key) &&
      value !== null &&
      value !== undefined &&
      typeof value !== 'object'
    )
    .map(([key, value]) => ({
      label: formatCategoryName(key).toUpperCase(),
      value: formatUnknownValue(value),
      tone: 'default' as const,
    }));
}



// ==================================================
// BUILD INSPECTION RECORDS FROM API
// ==================================================

function buildApiRecords(
  inspections: Inspection[],
): InspectionDisplayRecord[] {
  return inspections
    .map((inspection) => {
      const rawResult =
        (inspection.analysis_result ?? {}) as Record<string, unknown>;

      // Payload CV menyimpan ringkasan di analysis_result dan detail
      // per model di tasks. Keduanya dibaca tanpa membuang data aslinya.
      const summary = isObject(rawResult.analysis_result)
        ? rawResult.analysis_result
        : rawResult;

      const tasks = isObject(rawResult.tasks)
        ? rawResult.tasks
        : {};

      const getTask = (key: string): Record<string, unknown> => {
        const value = tasks[key];
        return isObject(value) ? value : {};
      };

      const getTaskSummary = (key: string): Record<string, unknown> => {
        const task = getTask(key);
        return isObject(task.summary) ? task.summary : {};
      };

      const getTaskDetections = (key: string): InspectionDetection[] => {
        const task = getTask(key);
        const direct = readDetections(task.detections);
        if (direct.length > 0) return direct;

        const taskSummary = getTaskSummary(key);
        const counts = taskSummary.counts_by_label;

        if (isObject(counts)) {
          return Object.entries(counts)
            .filter(([, count]) => Number(count) > 0)
            .map(([name, count]) => ({
              name,
              count: Number(count),
            }));
        }

        return [];
      };

      const getTaskKnown = (key: string): boolean => {
        return hasOwnKey(tasks, key) && isObject(tasks[key]);
      };

      const getTaskState = (key: string): string | null => {
        const task = getTask(key);
        const state = task.status ?? task.result_state;
        if (typeof state !== 'string') return null;

        const normalized = state.toLowerCase();
        if (['success', 'succeeded', 'completed', 'no_detection', 'not_detected'].includes(normalized)) {
          return 'Completed';
        }
        if (['failed', 'error'].includes(normalized)) return 'Failed';
        if (['processing', 'pending', 'running'].includes(normalized)) return 'Processing';
        return null;
      };

      const status = getAnalysisStatus(inspection.analysis_result ?? {});

      // DISEASE
      const diseaseTask = getTask('disease');
      const diseasesKnown =
        (hasOwnKey(summary, 'diseases') && summary.diseases !== null) ||
        getTaskKnown('disease');
      const diseases = readDetections(
        summary.diseases ?? diseaseTask.detections ?? getTaskSummary('disease').counts_by_label,
      ).length > 0
        ? readDetections(
            summary.diseases ?? diseaseTask.detections ?? getTaskSummary('disease').counts_by_label,
          )
        : getTaskDetections('disease');

      // FLOWER
      const flowerSummary = getTaskSummary('flower');
      const flowerRaw =
        summary.flower ??
        flowerSummary.flower_status ??
        flowerSummary.condition ??
        flowerSummary.classification;
      const flowerDetections = getTaskDetections('flower');
      const flowerStatus =
        normalizeStatus(flowerRaw) ??
        (flowerDetections.length === 1
          ? normalizeStatus(flowerDetections[0].name)
          : null);
      const flowerKnown =
        (hasOwnKey(summary, 'flower') && summary.flower !== null) ||
        getTaskKnown('flower');

      // PEST
      const pestTask = getTask('pest');
      const pestsKnown =
        (hasOwnKey(summary, 'pests') && summary.pests !== null) ||
        getTaskKnown('pest');
      const pests = readDetections(
        summary.pests ?? pestTask.detections,
      ).length > 0
        ? readDetections(summary.pests ?? pestTask.detections)
        : getTaskDetections('pest');

      // PALM / FRUIT HEALTH
      const healthSummary = getTaskSummary('palm_health');
      const healthRaw =
        summary.fruit_health ??
        summary.palm_health ??
        healthSummary.fruit_health ??
        healthSummary.health_status ??
        healthSummary.condition;
      const fruitHealthStatus =
        normalizeStatus(healthRaw) ??
        (getTaskDetections('palm_health').length > 0
          ? normalizeStatus(getTaskDetections('palm_health')[0].name)
          : null);
      const fruitHealthKnown =
        (hasOwnKey(summary, 'fruit_health') && summary.fruit_health !== null) ||
        (hasOwnKey(summary, 'palm_health') && summary.palm_health !== null) ||
        getTaskKnown('palm_health');

      // RIPENESS / FRUIT MATURITY
      const ripenessSummary = getTaskSummary('ripeness');
      const maturityRaw =
        summary.fruit_maturity ??
        summary.ripeness ??
        ripenessSummary.fruit_maturity ??
        ripenessSummary.maturity_status ??
        ripenessSummary.condition;
      const fruitMaturityStatus =
        normalizeStatus(maturityRaw) ??
        (getTaskDetections('ripeness').length > 0
          ? normalizeStatus(getTaskDetections('ripeness')[0].name)
          : null);
      const fruitMaturityKnown =
        (hasOwnKey(summary, 'fruit_maturity') && summary.fruit_maturity !== null) ||
        (hasOwnKey(summary, 'ripeness') && summary.ripeness !== null) ||
        getTaskKnown('ripeness');

      // Jika model berhasil dijalankan tetapi tidak ada objek terdeteksi,
      // kategori tetap dianggap sudah dianalisis.
      const categoryTaskKeys = ['disease', 'flower', 'pest', 'palm_health', 'ripeness'];
      const anyTaskCompleted = categoryTaskKeys.some(
        (key) => getTaskState(key) === 'Completed',
      );

      const effectiveStatus =
        status === 'No analysis' && anyTaskCompleted
          ? 'Completed'
          : status;

      const captureDate =
        parseDate(inspection.captured_at) ??
        parseDate(inspection.created_at);

      const sortTime = captureDate?.getTime() ?? 0;

      const analysisFields = buildAnalysisFields(
        effectiveStatus,
        diseases,
        diseasesKnown,
        flowerStatus,
        flowerKnown,
        pests,
        pestsKnown,
        fruitHealthStatus,
        fruitHealthKnown,
        fruitMaturityStatus,
        fruitMaturityKnown,
      );

      const extraFields = buildExtraFields(inspection.analysis_result ?? {});

      return {
        id: inspection.inspection_id,
        capturedAt: captureDate
          ? formatCaptureTime(captureDate)
          : '—',
        dateFilterKey: captureDate
          ? formatDateKey(captureDate)
          : '',
        dock: inspection.dock_id || '—',
        drone: inspection.drone_id || '—',
        diseases,
        diseasesKnown,
        flowerStatus,
        flowerKnown,
        pests,
        pestsKnown,
        fruitHealthStatus,
        fruitHealthKnown,
        fruitMaturityStatus,
        fruitMaturityKnown,
        status: effectiveStatus,
        imageUrl: inspection.file_url || inspection.file || null,
        analysisFields,
        extraFields,
        sortTime,
      };
    })
    .sort((a, b) => b.sortTime - a.sortTime);
}



// ==================================================
// DEMO HELPERS
// ==================================================

function getLegacyFlowerStatus(
  value: string,
): string | null {

  const normalized = value.toLowerCase();

  if (
    normalized.includes('not blooming') ||
    normalized.includes('belum mekar')
  ) {
    return 'not_blooming';
  }

  if (
    normalized.includes('blooming') ||
    normalized.includes('mekar')
  ) {
    return 'blooming';
  }

  return null;
}


function getLegacyMaturityStatus(
  value: string,
): string | null {

  const normalized = value.toLowerCase();

  if (
    normalized.includes('rotten') ||
    normalized.includes('busuk')
  ) {
    return 'rotten';
  }

  if (
    normalized.includes('unripe') ||
    normalized.includes('mentah')
  ) {
    return 'unripe';
  }

  if (
    normalized.includes('ripe') ||
    normalized.includes('matang')
  ) {
    return 'ripe';
  }

  return null;
}


// ==================================================
// BUILD DEMO RECORDS
// ==================================================

function buildDemoRecords(
  records: InspectionRecordRow[],
): InspectionDisplayRecord[] {

  return records.map((record, index) => {

    const flowerStatus =
      getLegacyFlowerStatus(record.flower);

    const fruitMaturityStatus =
      getLegacyMaturityStatus(record.maturity);

    const pestsKnown =
      Boolean(record.pest);

    const pests =
      record.pest &&
      record.pest.toLowerCase() !== 'none'
        ? [{ name: record.pest }]
        : [];

    const analysisFields: InspectionAnalysisField[] = [
      {
        label: 'PENYAKIT',
        value: 'Data demo',
        tone: 'default',
      },

      {
        label: 'BUNGA',
        value: record.flower,
        tone: 'default',
      },

      {
        label: 'HAMA',
        value:
          record.pest === 'None'
            ? 'Tidak terdeteksi'
            : record.pest,
        tone:
          record.pest === 'None'
            ? 'green'
            : 'default',
      },

      {
        label: 'KESEHATAN BUAH',
        value: 'Data demo',
        tone: 'default',
      },

      {
        label: 'KEMATANGAN BUAH',
        value: record.maturity,
        tone: 'default',
      },
    ];

    return {
      id: record.id,

      capturedAt: record.capturedAt,

      dateFilterKey: record.dateFilterKey,

      dock: record.dock,

      drone: '—',

      diseases: [],
      diseasesKnown: false,

      flowerStatus,
      flowerKnown: Boolean(flowerStatus),

      pests,
      pestsKnown,

      fruitHealthStatus: null,
      fruitHealthKnown: false,

      fruitMaturityStatus,
      fruitMaturityKnown: Boolean(
        fruitMaturityStatus,
      ),

      status: record.status,

      imageUrl: null,

      analysisFields,

      extraFields: [],

      sortTime: -index,
    };
  });
}


// ==================================================
// CSS STATUS HELPERS
// ==================================================

function getStatusClass(
  status: string,
): string {

  const value = status.toLowerCase();

  if (value === 'completed') {
    return 'cell-green';
  }

  if (value === 'processing') {
    return 'cell-amber';
  }

  if (value === 'failed') {
    return 'cell-red';
  }

  return 'cell-secondary';
}


function getHealthClass(
  value: string | null,
): string {

  if (value === 'healthy') {
    return 'cell-green';
  }

  if (value === 'unhealthy') {
    return 'cell-red';
  }

  return 'cell-secondary';
}


function getMaturityClass(
  value: string | null,
): string {

  if (value === 'ripe') {
    return 'cell-green';
  }

  if (value === 'rotten') {
    return 'cell-red';
  }

  if (value === 'unripe') {
    return 'cell-amber';
  }

  return 'cell-secondary';
}


function getDetectionClass(
  entries: InspectionDetection[],
  isKnown: boolean,
  status: string,
): string {

  if (status !== 'Completed' || !isKnown) {
    return 'cell-secondary';
  }

  return entries.length > 0
    ? 'cell-red'
    : 'cell-green';
}


function getStatusLabel(status: string): string {
  switch (status) {
    case 'Completed': return 'Selesai';
    case 'Processing': return 'Sedang diproses';
    case 'Failed': return 'Gagal';
    case 'No analysis': return 'Belum dianalisis';
    default: return status;
  }
}

// ==================================================
// INSPECTION RESULTS PAGE
// ==================================================

export function InspectionResultsPage({
  data,
}: InspectionResultsPageProps) {

  // ----------------------------------------
  // EXISTING FILTERS
  // ----------------------------------------

  const [selectedDate, setSelectedDate] =
    useState('ALL');

  const [selectedDock, setSelectedDock] =
    useState(ALL_DOCKS);

  const [searchQuery, setSearchQuery] =
    useState('');


  // ----------------------------------------
  // NEW FILTERS
  // ----------------------------------------

  const [diseaseQuery, setDiseaseQuery] =
    useState('');

  const [pestQuery, setPestQuery] =
    useState('');

  const [selectedFlower, setSelectedFlower] =
    useState('ALL');

  const [selectedFruitHealth, setSelectedFruitHealth] =
    useState('ALL');

  const [selectedFruitMaturity, setSelectedFruitMaturity] =
    useState('ALL');


  // ----------------------------------------
  // SELECTED RECORD
  // ----------------------------------------

  const [selectedRecordId, setSelectedRecordId] =
    useState(
      data.recordsSection.records[0]?.id ?? '',
    );


  // ----------------------------------------
  // API DATA
  // ----------------------------------------

  const [apiData, setApiData] =
    useState<InspectionApiData | null>(null);

  const [apiError, setApiError] =
    useState<string | null>(null);

  const [stationOptions, setStationOptions] =
    useState<string[]>([]);


  // ========================================
  // FETCH INSPECTIONS
  // ========================================

  useEffect(() => {

    let isActive = true;

    let isFetching = false;

    const loadInspectionData = async () => {

      if (isFetching) return;

      isFetching = true;

      try {

        const inspections = await getInspections();

        if (!isActive) return;

        setApiData({
          inspections,
        });

        setApiError(null);

        console.log(
          'Inspection API:',
          inspections,
        );

      } catch (error) {

        if (!isActive) return;

        const message =
          error instanceof Error
            ? error.message
            : 'Gagal memuat data inspeksi.';

        setApiError(message);

        console.error(
          'Gagal mengambil data inspeksi:',
          error,
        );

      } finally {

        isFetching = false;
      }
    };


    void loadInspectionData();

    const intervalId = window.setInterval(
      () => {
        void loadInspectionData();
      },
      30_000,
    );


    return () => {
      isActive = false;
      window.clearInterval(intervalId);
    };

  }, []);


  // ========================================
  // FETCH DOCKING STATIONS
  // ========================================

  useEffect(() => {

    let isActive = true;

    const loadDockingStations = async () => {

      try {

        const stations = await getDockingStations();

        if (!isActive) return;

        const stationIds = [
          ...new Set(
            stations
              .map((station) =>
                station.station_id?.trim()
              )
              .filter(
                (
                  stationId,
                ): stationId is string =>
                  Boolean(stationId),
              ),
          ),
        ];

        setStationOptions(stationIds);

      } catch (error) {

        console.error(
          'Gagal mengambil Docking Station:',
          error,
        );
      }
    };


    void loadDockingStations();

    return () => {
      isActive = false;
    };

  }, []);


  // ========================================
  // BUILD DEMO RECORDS
  // ========================================

  const demoRecords = useMemo(
    () =>
      buildDemoRecords(
        data.recordsSection.records,
      ),
    [data.recordsSection.records],
  );


  // ========================================
  // BUILD API RECORDS
  // ========================================

  const records = useMemo(
    () =>
      apiData
        ? buildApiRecords(apiData.inspections)
        : demoRecords,
    [apiData, demoRecords],
  );


  // ========================================
  // DOCK OPTIONS
  // ========================================

  const dockOptions = useMemo(() => {

    if (!apiData) {
      return [
        ALL_DOCKS,
        ...data.toolbar.dockOptions.filter(
          (option) => option !== ALL_DOCKS,
        ),
      ];
    }

    const inspectionDockIds = records
      .map((record) => record.dock)
      .filter((dock) => dock !== '—');

    return [
      ALL_DOCKS,
      ...new Set([
        ...stationOptions,
        ...inspectionDockIds,
      ]),
    ];

  }, [
    apiData,
    data.toolbar.dockOptions,
    records,
    stationOptions,
  ]);


  // ========================================
  // DATE OPTIONS
  // ========================================

  const dateOptions = useMemo(
    () => [
      ...new Set(
        records
          .map((record) => record.dateFilterKey)
          .filter(Boolean),
      ),
    ],
    [records],
  );


  // ========================================
  // FILTER RECORDS
  // Semua filter menggunakan AND
  // ========================================

  const filteredRecords = useMemo(() => {

    const query = searchQuery
      .trim()
      .toLowerCase();

    const diseaseSearch = diseaseQuery
      .trim()
      .toLowerCase();

    const pestSearch = pestQuery
      .trim()
      .toLowerCase();


    return records.filter((record) => {

      const matchesDate =
        selectedDate === 'ALL' ||
        record.dateFilterKey === selectedDate;


      const matchesDock =
        selectedDock === ALL_DOCKS ||
        record.dock === selectedDock;


      const matchesInspectionId =
        !query ||
        record.id.toLowerCase().includes(query);


      const matchesDisease =
        !diseaseSearch ||
        record.diseases.some((disease) =>
          disease.name
            .toLowerCase()
            .includes(diseaseSearch),
        );


      const matchesPest =
        !pestSearch ||
        record.pests.some((pest) =>
          pest.name
            .toLowerCase()
            .includes(pestSearch),
        );


      const matchesFlower =
        selectedFlower === 'ALL' ||
        (selectedFlower === 'NOT_DETECTED'
          ? record.status === 'Completed' && record.flowerKnown &&
            (!record.flowerStatus || ['not_detected', 'no_detection'].includes(record.flowerStatus))
          : record.flowerStatus === selectedFlower);


      const matchesFruitHealth =
        selectedFruitHealth === 'ALL' ||
        record.fruitHealthStatus ===
          selectedFruitHealth;


      const matchesFruitMaturity =
        selectedFruitMaturity === 'ALL' ||
        (selectedFruitMaturity === 'NOT_DETECTED'
          ? record.status === 'Completed' && record.fruitMaturityKnown &&
            (!record.fruitMaturityStatus || ['not_detected', 'no_detection'].includes(record.fruitMaturityStatus))
          : record.fruitMaturityStatus === selectedFruitMaturity);


      return (
        matchesDate &&
        matchesDock &&
        matchesInspectionId &&
        matchesDisease &&
        matchesPest &&
        matchesFlower &&
        matchesFruitHealth &&
        matchesFruitMaturity
      );
    });

  }, [
    records,
    selectedDate,
    selectedDock,
    searchQuery,
    diseaseQuery,
    pestQuery,
    selectedFlower,
    selectedFruitHealth,
    selectedFruitMaturity,
  ]);


  // ========================================
  // KEEP SELECTED RECORD VALID
  // ========================================

  useEffect(() => {

    if (filteredRecords.length === 0) {
      setSelectedRecordId('');
      return;
    }

    if (
      !filteredRecords.some(
        (record) => record.id === selectedRecordId,
      )
    ) {
      setSelectedRecordId(
        filteredRecords[0].id,
      );
    }

  }, [
    filteredRecords,
    selectedRecordId,
  ]);


  // ========================================
  // ACTIVE RECORD
  // ========================================

  const activeRecord =
    filteredRecords.find(
      (record) => record.id === selectedRecordId,
    ) ??
    filteredRecords[0] ??
    null;


  // ========================================
  // KPI
  // ========================================

  const kpis = useMemo(() => {

    if (!apiData) {
      return data.kpis.map((item) => ({
        ...item,
        label: ({
          'total-inspections': 'Total Inspeksi',
          'flower-detected': 'Bunga Terdeteksi',
          'health-alerts': 'Peringatan Kesehatan',
          'pest-alerts': 'Peringatan Hama',
        } as Record<string, string>)[item.id] ?? item.label,
        note: ({
          'total-inspections': 'Data inspeksi',
          'flower-detected': 'Bunga mekar',
          'health-alerts': 'Buah tidak sehat',
          'pest-alerts': 'Temuan hama',
        } as Record<string, string>)[item.id] ?? item.note,
      }));
    }

    const total = records.length;

    const flowerCount = records.filter(
      (record) =>
        record.flowerStatus === 'blooming',
    ).length;

    const healthCount = records.filter(
      (record) =>
        record.fruitHealthStatus === 'unhealthy',
    ).length;

    const pestCount = records.filter(
      (record) =>
        record.pests.length > 0,
    ).length;


    return data.kpis.map((item) => {

      switch (item.id) {

        case 'total-inspections':
          return {
            ...item,
            label: 'Total Inspeksi',
            value: String(total),
            note: 'Data inspeksi · API',
          };

        case 'flower-detected':
          return {
            ...item,
            label: 'Bunga Terdeteksi',
            value: String(flowerCount).padStart(2, '0'),
            note: 'Bunga mekar · API',
          };

        case 'health-alerts':
          return {
            ...item,
            label: 'Peringatan Kesehatan',
            value: String(healthCount).padStart(2, '0'),
            note: 'Buah tidak sehat · API',
          };

        case 'pest-alerts':
          return {
            ...item,
            label: 'Peringatan Hama',
            value: String(pestCount).padStart(2, '0'),
            note: 'Temuan hama · API',
          };

        default:
          return item;
      }

    });

  }, [
    apiData,
    data.kpis,
    records,
  ]);


  // ========================================
  // HEADER
  // ========================================

  const headerData = useMemo(
    () => ({
      ...data.header,
       title: 'Hasil Inspeksi',
       subtitle: 'Catatan hasil inspeksi AI untuk pemantauan kelapa sawit',

      badgeLabel: apiData
        ? apiData.inspections.length > 0
          ? 'API LANGSUNG'
          : 'API TERHUBUNG'
        : data.header.badgeLabel,

    }),
    [apiData, data.header],
  );


  // ========================================
  // DETAIL FIELDS
  // ========================================

  const analysisFields = activeRecord
    ? [
        ...activeRecord.analysisFields,
        ...activeRecord.extraFields,
      ]
    : apiData
      ? [
          {
            label: 'PENYAKIT',
            value: 'Tidak ada data',
            tone: 'default' as const,
          },
          {
            label: 'BUNGA',
            value: 'Tidak ada data',
            tone: 'default' as const,
          },
          {
            label: 'HAMA',
            value: 'Tidak ada data',
            tone: 'default' as const,
          },
          {
            label: 'KESEHATAN BUAH',
            value: 'Tidak ada data',
            tone: 'default' as const,
          },
          {
            label: 'KEMATANGAN BUAH',
            value: 'Tidak ada data',
            tone: 'default' as const,
          },
        ]
      : data.latestSection.defaultFields;


  const latestBadge = activeRecord
    ? getStatusLabel(activeRecord.status).toUpperCase()
    : apiData
      ? 'TIDAK ADA DATA'
      : data.latestSection.badge;


  // ========================================
  // TABLE DISPLAY HELPERS
  // ========================================

  const getDiseaseTableValue = (
    record: InspectionDisplayRecord,
  ) =>
    getDetectionDisplay(
      record.diseases,
      record.diseasesKnown,
      record.status,
    );


  const getPestTableValue = (
    record: InspectionDisplayRecord,
  ) =>
    getDetectionDisplay(
      record.pests,
      record.pestsKnown,
      record.status,
    );


  const getFlowerTableValue = (
    record: InspectionDisplayRecord,
  ) =>
    getEnumDisplay(
      record.flowerStatus,
      record.flowerKnown,
      record.status,
      {
        blooming: 'Mekar',
        not_blooming: 'Belum mekar',
          not_detected: 'Tidak terdeteksi',
          no_detection: 'Tidak terdeteksi',
      },
    );


  const getFruitHealthTableValue = (
    record: InspectionDisplayRecord,
  ) =>
    getEnumDisplay(
      record.fruitHealthStatus,
      record.fruitHealthKnown,
      record.status,
      {
        healthy: 'Sehat',
        unhealthy: 'Tidak sehat',
      },
    );


  const getFruitMaturityTableValue = (
    record: InspectionDisplayRecord,
  ) =>
    getEnumDisplay(
      record.fruitMaturityStatus,
      record.fruitMaturityKnown,
      record.status,
      {
        unripe: 'Mentah',
        ripe: 'Matang',
        rotten: 'Busuk',
          not_detected: 'Tidak terdeteksi',
          no_detection: 'Tidak terdeteksi',
      },
    );


  // ========================================
  // RENDER
  // ========================================

  return (
    <div className="content-stack">

      <PageHeader data={headerData} />

      <KpiRow items={kpis} />


      {/* ==================================
          FILTER TOOLBAR
      ================================== */}

      <div
        className="records-toolbar"
        role="region"
        aria-label="Filter data inspeksi"
        style={{ flexWrap: 'wrap' }}
      >

        <span className="records-toolbar-label">
          Data inspeksi
        </span>


        {/* DATE */}

        <select
          className="toolbar-control toolbar-select-date"
          aria-label="Filter berdasarkan tanggal inspeksi"
          value={selectedDate}
          onChange={(event) =>
            setSelectedDate(event.target.value)
          }
        >
          <option value="ALL">
            Semua tanggal
          </option>

          {dateOptions.map((date) => (
            <option key={date} value={date}>
              {date}
            </option>
          ))}
        </select>


        {/* DOCK */}

        <select
          className="toolbar-control toolbar-select-dock"
          aria-label="Filter berdasarkan stasiun docking"
          value={selectedDock}
          onChange={(event) =>
            setSelectedDock(event.target.value)
          }
        >
          {dockOptions.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>


        {/* INSPECTION ID */}

        <input
          type="text"
          className="toolbar-control toolbar-search"
          placeholder="Cari ID inspeksi..."
          aria-label="Cari ID inspeksi"
          value={searchQuery}
          onChange={(event) =>
            setSearchQuery(event.target.value)
          }
        />


        {/* DISEASE */}

        <input
          type="text"
          className="toolbar-control"
          placeholder="Cari penyakit..."
          aria-label="Cari penyakit"
          value={diseaseQuery}
          onChange={(event) =>
            setDiseaseQuery(event.target.value)
          }
        />


        {/* FLOWER */}

        <select
          className="toolbar-control"
          aria-label="Filter kondisi bunga"
          value={selectedFlower}
          onChange={(event) =>
            setSelectedFlower(event.target.value)
          }
        >
          <option value="ALL">
            Semua kondisi bunga
          </option>

          <option value="blooming">
            Mekar
          </option>

          <option value="not_blooming">
            Belum mekar
          </option>
          <option value="NOT_DETECTED">
            Tidak terdeteksi
          </option>
        </select>


        {/* PEST */}

        <input
          type="text"
          className="toolbar-control"
          placeholder="Cari hama..."
          aria-label="Cari hama"
          value={pestQuery}
          onChange={(event) =>
            setPestQuery(event.target.value)
          }
        />


        {/* FRUIT HEALTH */}

        <select
          className="toolbar-control"
          aria-label="Filter kesehatan buah"
          value={selectedFruitHealth}
          onChange={(event) =>
            setSelectedFruitHealth(
              event.target.value,
            )
          }
        >
          <option value="ALL">
            Semua kondisi buah
          </option>

          <option value="healthy">
            Sehat
          </option>

          <option value="unhealthy">
            Tidak sehat
          </option>
        </select>


        {/* FRUIT MATURITY */}

        <select
          className="toolbar-control"
          aria-label="Filter kematangan buah"
          value={selectedFruitMaturity}
          onChange={(event) =>
            setSelectedFruitMaturity(
              event.target.value,
            )
          }
        >
          <option value="ALL">
            Semua kematangan
          </option>

          <option value="unripe">
            Mentah
          </option>

          <option value="ripe">
            Matang
          </option>

          <option value="rotten">
            Busuk
          </option>
          <option value="NOT_DETECTED">
            Tidak terdeteksi
          </option>
        </select>

      </div>


      {/* ==================================
          API ERROR
      ================================== */}

      {apiError && !apiData && (
        <p
          className="cell-secondary"
          role="status"
        >
          Inspection API unavailable.
          Showing demo data.
        </p>
      )}


      {/* ==================================
          INSPECTION DETAIL
      ================================== */}

      <Card
        title="Inspeksi Terbaru"
        headerRight={
          <Badge
            label={latestBadge}
            variant="green"
          />
        }
        className="inspection-detail-card"
      >

        <div className="inspection-detail-body">

          {activeRecord?.imageUrl ? (

            <img
              className="inspection-detail-thumbnail"
              src={activeRecord.imageUrl}
              alt={`Inspeksi ${activeRecord.id}`}
              style={{ objectFit: 'cover' }}
            />

          ) : (

            <div
              className="inspection-detail-thumbnail"
              role="img"
              aria-label="Gambar inspeksi tidak tersedia"
            />

          )}


          <div className="inspection-detail-results">

            <span className="inspection-results-heading">
              HASIL ANALISIS
            </span>


            {activeRecord && (
              <span className="inspection-results-heading">
                {activeRecord.id}
                {' · '}
                {activeRecord.dock}

                {activeRecord.drone !== '—'
                  ? ` · ${activeRecord.drone}`
                  : ''}
              </span>
            )}


            <div className="inspection-field-list">

              {analysisFields.map((field) => (

                <div
                  key={field.label}
                  className="inspection-field-card"
                >

                  <span className="inspection-field-label">
                    {field.label}
                  </span>

                  <span
                    className={`inspection-field-value ${
                      field.tone === 'green'
                        ? 'inspection-field-value--green'
                        : ''
                    }`}
                  >
                    {field.value}
                  </span>

                </div>

              ))}

            </div>
          </div>
        </div>
      </Card>


      {/* ==================================
          INSPECTION TABLE
      ================================== */}

      <Card
        title={data.recordsSection.title}
        headerRight={
          <span className="records-sample-label">
            {apiData
              ? `${records.length} INSPEKSI`
              : data.recordsSection.sampleBadgeText}
          </span>
        }
        className="inspection-records-card"
      >

        <div className="records-table-wrap">

          <table className="records-table">

            <thead>
              <tr>
                <th>ID INSPEKSI</th>
                <th>WAKTU PENGAMBILAN</th>
                <th>STASIUN DOCKING</th>
                <th>PENYAKIT</th>
                <th>BUNGA</th>
                <th>HAMA</th>
                <th>KESEHATAN BUAH</th>
                <th>KEMATANGAN BUAH</th>
                <th>STATUS</th>
              </tr>
            </thead>


            <tbody>

              {filteredRecords.length > 0 ? (

                filteredRecords.map((record) => {

                  const isSelected =
                    record.id === activeRecord?.id;

                  return (

                    <tr
                      key={record.id}

                      className={
                        isSelected
                          ? 'records-row records-row--selected'
                          : 'records-row'
                      }

                      onClick={() =>
                        setSelectedRecordId(record.id)
                      }
                    >

                      {/* INSPECTION */}

                      <td className="cell-primary">
                        {record.id}
                      </td>


                      {/* CAPTURED AT */}

                      <td className="cell-secondary">
                        {record.capturedAt}
                      </td>


                      {/* DOCK */}

                      <td className="cell-primary">
                        {record.dock}
                      </td>


                      {/* DISEASE */}

                      <td
                        className={getDetectionClass(
                          record.diseases,
                          record.diseasesKnown,
                          record.status,
                        )}
                      >
                        {getDiseaseTableValue(record)}
                      </td>


                      {/* FLOWER */}

                      <td className="cell-primary">
                        {getFlowerTableValue(record)}
                      </td>


                      {/* PEST */}

                      <td
                        className={getDetectionClass(
                          record.pests,
                          record.pestsKnown,
                          record.status,
                        )}
                      >
                        {getPestTableValue(record)}
                      </td>


                      {/* FRUIT HEALTH */}

                      <td
                        className={getHealthClass(
                          record.fruitHealthStatus,
                        )}
                      >
                        {getFruitHealthTableValue(record)}
                      </td>


                      {/* FRUIT MATURITY */}

                      <td
                        className={getMaturityClass(
                          record.fruitMaturityStatus,
                        )}
                      >
                        {getFruitMaturityTableValue(record)}
                      </td>


                      {/* STATUS */}

                      <td
                        className={getStatusClass(
                          record.status,
                        )}
                      >
                        {getStatusLabel(record.status)}
                      </td>

                    </tr>

                  );
                })

              ) : (

                <tr>
                  <td
                    colSpan={9}
                    className="cell-secondary"
                  >
                    No inspection records found.
                  </td>
                </tr>

              )}

            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}