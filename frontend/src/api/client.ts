import type {
  DashboardResponse,
  DeleteProfileResponse,
  DraftSaveResponse,
  ExerciseDetailResponse,
  GamificationOverviewResponse,
  HealthResponse,
  HintUnlockResponse,
  JsonBackupPayload,
  LessonReadResponse,
  ModuleDetailResponse,
  ModuleSummary,
  PlaygroundRunRequest,
  PlaygroundRunResponse,
  PlaygroundTemplatesResponse,
  ProfileCreateRequest,
  ProfileListItem,
  ProfileResponse,
  ProfilesListResponse,
  ProfileUpdateRequest,
  RestoreSummaryResponse,
  RoadmapResponse,
  RunResponse,
  SnapshotCreateRequest,
  SnapshotInfo,
  SnapshotsListResponse,
  SolutionResponse,
  SubmissionDetailResponse,
  SubmissionResponse,
  SubmissionSummary,
  SubmissionsListResponse,
  SubmissionsQuery,
  TutorRequest,
  TutorResponse,
} from './types';

export const ACTIVE_USER_STORAGE_KEY = 'pra_active_user_id';
export const DEFAULT_USER_ID = 'default';
export const ACTIVE_USER_CHANGED_EVENT = 'pra:active-user-changed';

export function getActiveUserId(): string {
  if (typeof window === 'undefined') return DEFAULT_USER_ID;
  try {
    const raw = window.localStorage.getItem(ACTIVE_USER_STORAGE_KEY);
    const cleaned = raw?.trim();
    return cleaned && cleaned.length > 0 ? cleaned : DEFAULT_USER_ID;
  } catch {
    return DEFAULT_USER_ID;
  }
}

export function setActiveUserId(userId: string): string {
  const cleaned = userId.trim();
  const nextId = cleaned.length > 0 ? cleaned : DEFAULT_USER_ID;
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(ACTIVE_USER_STORAGE_KEY, nextId);
    } catch {
      // Ignore storage quota or private-mode restriction
    }
    window.dispatchEvent(new CustomEvent<string>(ACTIVE_USER_CHANGED_EVENT, { detail: nextId }));
  }
  return nextId;
}

export class ApiError extends Error {
  public readonly status: number;
  public readonly detail: string;
  public readonly payload: unknown;
  public readonly isNetworkError: boolean;

  constructor(
    message: string,
    options: {
      status: number;
      detail?: string;
      payload?: unknown;
      isNetworkError?: boolean;
    },
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = options.status;
    this.detail = options.detail ?? message;
    this.payload = options.payload;
    this.isNetworkError = options.isNetworkError ?? false;
  }
}

function extractErrorDetail(payload: unknown, fallback: string): string {
  if (typeof payload === 'string' && payload.trim().length > 0) {
    return payload;
  }
  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>;
    if (typeof record.detail === 'string' && record.detail.trim().length > 0) {
      return record.detail;
    }
    if (typeof record.message === 'string' && record.message.trim().length > 0) {
      return record.message;
    }
    if (Array.isArray(record.detail) && record.detail.length > 0) {
      return record.detail
        .map((entry) => {
          if (entry && typeof entry === 'object' && 'msg' in entry) {
            return String((entry as { msg: unknown }).msg);
          }
          return String(entry);
        })
        .join('; ');
    }
  }
  return fallback;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let payload: unknown = null;
  const contentType = response.headers.get('content-type') ?? '';
  try {
    if (contentType.includes('application/json')) {
      payload = await response.json();
    } else {
      const text = await response.text();
      payload = text || null;
    }
  } catch {
    payload = null;
  }

  const fallback = `Erro HTTP ${response.status}${response.statusText ? ` (${response.statusText})` : ''}`;
  const detail = extractErrorDetail(payload, fallback);
  return new ApiError(detail, {
    status: response.status,
    detail,
    payload,
  });
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const activeUserId = getActiveUserId();
  const headers = new Headers(init?.headers);
  if (init?.body !== undefined && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (!headers.has('Accept')) {
    headers.set('Accept', 'application/json');
  }
  if (!headers.has('X-User-Id')) {
    headers.set('X-User-Id', activeUserId);
  }

  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers,
    });
  } catch (error) {
    const message =
      error instanceof Error
        ? `Falha de conexão com a API local: ${error.message}`
        : 'Falha de conexão com a API local.';
    throw new ApiError(message, {
      status: 0,
      detail: message,
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    const apiError = await parseErrorResponse(response);
    if (
      apiError.status === 404 &&
      activeUserId !== DEFAULT_USER_ID &&
      !path.startsWith('/api/profiles') &&
      /perfil\b.*não encontrado/i.test(apiError.detail)
    ) {
      setActiveUserId(DEFAULT_USER_ID);
      const fallbackHeaders = new Headers(headers);
      fallbackHeaders.set('X-User-Id', DEFAULT_USER_ID);
      const retryResponse = await fetch(path, {
        ...init,
        headers: fallbackHeaders,
      });
      if (!retryResponse.ok) {
        throw await parseErrorResponse(retryResponse);
      }
      return (await retryResponse.json()) as T;
    }
    throw apiError;
  }

  return (await response.json()) as T;
}

function encodeSegment(segment: string): string {
  return encodeURIComponent(segment);
}

// ============================================================================
// Health, Profile, Dashboard & Roadmap
// ============================================================================

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/api/health', { signal });
}

export function getProfile(signal?: AbortSignal): Promise<ProfileResponse> {
  return requestJson<ProfileResponse>('/api/profile', { signal });
}

export function updateProfile(body: ProfileUpdateRequest): Promise<ProfileResponse> {
  return requestJson<ProfileResponse>('/api/profile', {
    method: 'PATCH',
    body: JSON.stringify(body),
  });
}

export function listProfiles(signal?: AbortSignal): Promise<ProfilesListResponse> {
  return requestJson<ProfilesListResponse>('/api/profiles', { signal });
}

export function createProfile(body: ProfileCreateRequest): Promise<ProfileListItem> {
  return requestJson<ProfileListItem>('/api/profiles', {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

export function deleteProfile(profileId: string): Promise<DeleteProfileResponse> {
  return requestJson<DeleteProfileResponse>(`/api/profiles/${encodeSegment(profileId)}`, {
    method: 'DELETE',
  });
}

export function getDashboard(signal?: AbortSignal): Promise<DashboardResponse> {
  return requestJson<DashboardResponse>('/api/dashboard', { signal });
}

export function getRoadmap(signal?: AbortSignal): Promise<RoadmapResponse> {
  return requestJson<RoadmapResponse>('/api/roadmap', { signal });
}

// ============================================================================
// Modules & Lessons
// ============================================================================

export async function getModules(signal?: AbortSignal): Promise<ModuleSummary[]> {
  const data = await requestJson<ModuleSummary[] | { modules: ModuleSummary[] }>('/api/modules', {
    signal,
  });
  return Array.isArray(data) ? data : data.modules;
}

export function getModuleDetail(
  moduleId: string,
  signal?: AbortSignal,
): Promise<ModuleDetailResponse> {
  return requestJson<ModuleDetailResponse>(`/api/modules/${encodeSegment(moduleId)}`, {
    signal,
  });
}

export function markLessonRead(moduleId: string, lessonId: string): Promise<LessonReadResponse> {
  return requestJson<LessonReadResponse>(
    `/api/modules/${encodeSegment(moduleId)}/lessons/${encodeSegment(lessonId)}/read`,
    {
      method: 'POST',
    },
  );
}

// ============================================================================
// Exercises, Projects, Execution & Conditional Solution
// ============================================================================

export function getExerciseDetail(
  exerciseId: string,
  signal?: AbortSignal,
): Promise<ExerciseDetailResponse> {
  return requestJson<ExerciseDetailResponse>(`/api/exercises/${encodeSegment(exerciseId)}`, {
    signal,
  });
}

export function saveExerciseDraft(exerciseId: string, code: string): Promise<DraftSaveResponse> {
  return requestJson<DraftSaveResponse>(`/api/exercises/${encodeSegment(exerciseId)}/draft`, {
    method: 'PUT',
    body: JSON.stringify({ code }),
  });
}

export function runExercise(exerciseId: string, code: string): Promise<RunResponse> {
  return requestJson<RunResponse>(`/api/exercises/${encodeSegment(exerciseId)}/run`, {
    method: 'POST',
    body: JSON.stringify({ code }),
  });
}

export function submitExercise(exerciseId: string, code: string): Promise<SubmissionResponse> {
  return requestJson<SubmissionResponse>(`/api/exercises/${encodeSegment(exerciseId)}/submit`, {
    method: 'POST',
    body: JSON.stringify({ code }),
  });
}

export function unlockNextHint(exerciseId: string): Promise<HintUnlockResponse> {
  return requestJson<HintUnlockResponse>(
    `/api/exercises/${encodeSegment(exerciseId)}/hints/unlock`,
    {
      method: 'POST',
    },
  );
}

export function getExerciseSolution(
  exerciseId: string,
  signal?: AbortSignal,
): Promise<SolutionResponse> {
  return requestJson<SolutionResponse>(`/api/exercises/${encodeSegment(exerciseId)}/solution`, {
    signal,
  });
}

export function requestSocraticTutor(
  exerciseId: string,
  body: TutorRequest,
): Promise<TutorResponse> {
  return requestJson<TutorResponse>(`/api/exercises/${encodeSegment(exerciseId)}/tutor`, {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// ============================================================================
// Playground Científico Livre (NS-3 / 5G-LENA, PyTorch, Open RAN)
// ============================================================================

export function getPlaygroundTemplates(signal?: AbortSignal): Promise<PlaygroundTemplatesResponse> {
  return requestJson<PlaygroundTemplatesResponse>('/api/playground/templates', { signal });
}

export function runPlayground(body: PlaygroundRunRequest): Promise<PlaygroundRunResponse> {
  return requestJson<PlaygroundRunResponse>('/api/playground/run', {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// ============================================================================
// Gamification, Submissions & Backups
// ============================================================================

export function getGamificationOverview(
  signal?: AbortSignal,
): Promise<GamificationOverviewResponse> {
  return requestJson<GamificationOverviewResponse>('/api/gamification/overview', { signal });
}

export async function getSubmissions(
  query: SubmissionsQuery = {},
  signal?: AbortSignal,
): Promise<SubmissionsListResponse> {
  const params = new URLSearchParams();
  if (query.module_id) params.set('module_id', query.module_id);
  if (query.exercise_id) params.set('exercise_id', query.exercise_id);
  if (query.limit !== undefined) params.set('limit', String(query.limit));
  if (query.offset !== undefined) params.set('offset', String(query.offset));

  const qs = params.toString();
  const path = qs ? `/api/submissions?${qs}` : '/api/submissions';
  const data = await requestJson<SubmissionsListResponse | SubmissionSummary[]>(path, {
    signal,
  });

  if (Array.isArray(data)) {
    return {
      items: data,
      total: data.length,
      limit: query.limit ?? 20,
      offset: query.offset ?? 0,
    };
  }
  return data;
}

export function getSubmissionDetail(
  submissionId: string,
  signal?: AbortSignal,
): Promise<SubmissionDetailResponse> {
  return requestJson<SubmissionDetailResponse>(
    `/api/submissions/${encodeSegment(submissionId)}`,
    { signal },
  );
}

export async function exportBackup(): Promise<{ blob: Blob; filename: string }> {
  let response: Response;
  try {
    response = await fetch('/api/backup/export', {
      headers: {
        'X-User-Id': getActiveUserId(),
      },
    });
  } catch (error) {
    const message =
      error instanceof Error
        ? `Falha ao exportar banco de dados: ${error.message}`
        : 'Falha ao exportar banco de dados.';
    throw new ApiError(message, {
      status: 0,
      detail: message,
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const disposition = response.headers.get('content-disposition') ?? '';
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  const filename = match?.[1] ?? 'academy-backup.db';
  const blob = await response.blob();
  return { blob, filename };
}

export function exportBackupJson(signal?: AbortSignal): Promise<JsonBackupPayload> {
  return requestJson<JsonBackupPayload>('/api/backup/export/json', { signal });
}

export function restoreBackup(file: File): Promise<RestoreSummaryResponse> {
  const formData = new FormData();
  formData.append('file', file);
  return requestJson<RestoreSummaryResponse>('/api/backup/restore', {
    method: 'POST',
    body: formData,
  });
}

export function restoreBackupJson(
  payload: JsonBackupPayload | Record<string, unknown>,
): Promise<RestoreSummaryResponse> {
  return requestJson<RestoreSummaryResponse>('/api/backup/restore/json', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function listSnapshots(signal?: AbortSignal): Promise<SnapshotInfo[]> {
  const data = await requestJson<SnapshotInfo[] | SnapshotsListResponse>(
    '/api/backup/snapshots',
    { signal },
  );
  return Array.isArray(data) ? data : data.snapshots;
}

export function createSnapshot(body: SnapshotCreateRequest = {}): Promise<SnapshotInfo> {
  return requestJson<SnapshotInfo>('/api/backup/snapshots', {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

export function restoreSnapshot(snapshotId: string): Promise<RestoreSummaryResponse> {
  return requestJson<RestoreSummaryResponse>(
    `/api/backup/snapshots/${encodeSegment(snapshotId)}/restore`,
    {
      method: 'POST',
    },
  );
}
