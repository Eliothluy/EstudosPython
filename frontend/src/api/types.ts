export type Difficulty =
  | 'very_easy'
  | 'easy'
  | 'intermediate'
  | 'hard'
  | 'advanced'
  | 'challenge'
  | 'project';

export type ExerciseStatus = 'not_started' | 'in_progress' | 'passed';

export type SandboxEngine = 'docker' | 'bwrap';

export type XpSourceType = 'exercise' | 'project' | 'achievement';

export type BackupRestoreSource = 'json' | 'upload_db' | 'snapshot';

export interface HealthDatabaseStatus {
  status: string;
  journal_mode: string;
}

export interface HealthSandboxStatus {
  active_engine: SandboxEngine | 'unavailable' | string;
  docker_available: boolean;
  bwrap_available: boolean;
  image: string;
}

export interface HealthContentCounts {
  modules: number;
  exercises: number;
  projects: number;
}

export interface HealthOllamaStatus {
  enabled: boolean;
  available: boolean;
  model: string;
}

export interface HealthResponse {
  status: string;
  version: string;
  database: HealthDatabaseStatus;
  sandbox: HealthSandboxStatus;
  content: HealthContentCounts;
  ollama?: HealthOllamaStatus | null;
}

export interface ProfileResponse {
  id: string;
  name: string;
  research_track: string;
  created_at: string;
  total_xp: number;
  level: number;
  level_title: string;
  next_level_xp: number | null;
  current_streak: number;
  longest_streak: number;
}

export interface ProfileUpdateRequest {
  name?: string | null;
  research_track?: string | null;
}

export interface ProfileCreateRequest {
  id?: string | null;
  name: string;
  research_track?: string;
}

export interface ProfileListItem {
  id: string;
  name: string;
  research_track: string;
  created_at: string;
  total_xp: number;
  level: number;
  level_title: string;
}

export interface ProfilesListResponse {
  profiles: ProfileListItem[];
}

export interface DeleteProfileResponse {
  deleted: boolean;
  id: string;
}

export interface LevelProgressItem {
  level: number;
  title: string;
  min_xp: number;
  badge: string;
  reached: boolean;
}

export type LevelDefinition = LevelProgressItem;

export interface AchievementStatus {
  id: string;
  title: string;
  description: string;
  category: string;
  icon: string;
  xp_bonus: number;
  unlocked: boolean;
  unlocked_at: string | null;
}

export type AchievementItem = AchievementStatus;

export interface XpLedgerEntry {
  id: number;
  source_type: XpSourceType | string;
  source_id: string;
  xp_amount: number;
  created_at: string;
}

export interface ConceptMasteryItem {
  concept: string;
  name?: string | null;
  domain?: string | null;
  description?: string | null;
  katex_formula?: string | null;
  attempts: number;
  failures: number;
  passes: number;
  accuracy: number;
  mastery_rate?: number | null;
  last_attempt_at?: string | null;
}

export interface StreakInfo {
  current: number;
  longest: number;
}

export interface GamificationOverviewResponse {
  total_xp: number;
  current_level: LevelProgressItem;
  levels: LevelProgressItem[];
  achievements: AchievementStatus[];
  xp_ledger: XpLedgerEntry[];
  concept_mastery: ConceptMasteryItem[];
  streak: StreakInfo;
}

export interface SubmissionSummary {
  id: string;
  exercise_id: string;
  exercise_title?: string | null;
  module_id?: string | null;
  passed: boolean;
  score: number;
  public_passed: number;
  public_total: number;
  hidden_passed: number;
  hidden_total: number;
  error_type: string | null;
  execution_time_ms: number;
  timed_out: boolean;
  sandbox_engine: SandboxEngine | string;
  xp_awarded: number;
  created_at: string;
}

export interface TestCaseResult {
  id: string;
  name: string;
  visibility: 'public' | 'hidden';
  passed: boolean;
  error?: string | null;
  hint_on_fail?: string | null;
}

export type TestCaseResultView = TestCaseResult;

export interface PedagogicalConceptCard {
  id?: string;
  concept?: string;
  name?: string;
  title?: string;
  domain?: string | null;
  description?: string | null;
  explanation?: string | null;
  summary?: string | null;
  katex_formula?: string | null;
  formula?: string | null;
}

export interface PedagogicalHiddenSummary {
  passed?: number;
  total?: number;
  failed?: number;
  summary?: string;
  message?: string;
  hints?: string[];
}

export interface PedagogicalHintRecommendation {
  level?: number;
  available?: boolean;
  unlocked_count?: number;
  total_hints?: number;
  message?: string;
  recommendation?: string;
}

export interface PedagogicalSolutionNotice {
  available?: boolean;
  unlocked?: boolean;
  failed_attempts?: number;
  failed_attempts_count?: number;
  remaining_failures?: number;
  threshold?: number;
  message?: string;
}

export interface ReinforcementExerciseItem {
  id: string;
  title: string;
  difficulty: Difficulty | string;
  unit?: string | null;
  order?: number;
  status?: ExerciseStatus | string;
  reason?: string;
}

export interface BeginnerMiniExample {
  concept: string;
  title: string;
  code: string;
  line_explanations: string[];
}

export interface PedagogicalFeedbackData {
  passed?: boolean;
  status?: string;
  headline?: string;
  title?: string;
  diagnosis?: string;
  summary?: string;
  message?: string;
  error_type?: string | null;
  error_category?: 'syntax' | 'logic' | 'runtime' | string | null;
  error_category_label?: string | null;
  hold_advancement?: boolean;
  reinforcement_exercises?: ReinforcementExerciseItem[];
  error_explanation?: string | null;
  explanation?: string | null;
  error_detail?: string | null;
  cause?: string | null;
  pedagogical_note?: string | null;
  next_steps?: string[] | string;
  recommendations?: string[] | string;
  action_items?: string[] | string;
  related_concepts?: Array<PedagogicalConceptCard | string>;
  concept_cards?: Array<PedagogicalConceptCard | string>;
  concepts?: Array<PedagogicalConceptCard | string>;
  hidden_summary?: string | PedagogicalHiddenSummary | null;
  hidden_tests_summary?: string | PedagogicalHiddenSummary | null;
  recommended_hint?: string | PedagogicalHintRecommendation | null;
  next_hint?: string | PedagogicalHintRecommendation | null;
  hint_recommendation?: string | PedagogicalHintRecommendation | null;
  suggested_hint_level?: number | null;
  solution_unlock_notice?: string | PedagogicalSolutionNotice | null;
  solution_notice?: string | PedagogicalSolutionNotice | null;
  solution_available?: boolean;
  failures_until_solution?: number | null;
  remaining_failures_for_solution?: number | null;
  [key: string]: unknown;
}

export interface SubmissionDetailResponse extends SubmissionSummary {
  code: string;
  stdout: string;
  stderr: string;
  feedback: PedagogicalFeedbackData;
  test_results: TestCaseResult[];
}

export interface SubmissionsQuery {
  module_id?: string;
  exercise_id?: string;
  limit?: number;
  offset?: number;
}

export interface SubmissionsListResponse {
  items: SubmissionSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface DashboardStats {
  modules_unlocked: number;
  modules_mastered: number;
  exercises_passed: number;
  exercises_total: number;
  projects_passed: number;
  projects_total: number;
  lessons_read: number;
  total_submissions: number;
}

export interface RecommendedItem {
  exercise_id: string;
  id?: string;
  module_id: string;
  module_title?: string | null;
  order?: number | null;
  title: string;
  difficulty: Difficulty | string;
  xp: number;
  status?: string;
  reason: string;
}

export interface WeakConceptItem {
  concept: string;
  name?: string | null;
  domain?: string | null;
  description?: string | null;
  katex_formula?: string | null;
  attempts: number;
  failures: number;
  passes: number;
  accuracy: number;
  mastery_rate?: number | null;
  last_attempt_at?: string | null;
}

export interface DashboardResponse {
  profile: ProfileResponse;
  stats: DashboardStats;
  next_recommended: RecommendedItem | null;
  recent_submissions: SubmissionSummary[];
  recent_achievements: AchievementStatus[];
  weak_concepts: WeakConceptItem[];
}

export interface RoadmapModuleItem {
  id: string;
  order: number;
  tier: string;
  title: string;
  subtitle: string;
  is_unlocked: boolean;
  is_mastered: boolean;
  exercises_passed: number;
  exercises_total: number;
  unlock_next_min_exercises: number;
  mastery_min_exercises: number;
  project_passed: boolean;
  lessons_read_count: number;
  lessons_total: number;
  xp_earned: number;
  xp_possible: number;
}

export interface RoadmapResponse {
  modules: RoadmapModuleItem[];
}

export interface ModuleSummary {
  id: string;
  order: number;
  tier: string;
  title: string;
  subtitle: string;
  description: string;
  is_unlocked: boolean;
  is_mastered: boolean;
  exercises_passed: number;
  exercises_total: number;
  project_passed: boolean;
  lessons_read_count: number;
  lessons_total: number;
  xp_earned: number;
  xp_possible: number;
}

export interface LessonCodeExample {
  title: string;
  code: string;
  explanation?: string | null;
}

export interface ModuleLessonItem {
  id: string;
  order: number;
  title: string;
  summary: string;
  concepts: string[];
  content_markdown: string;
  code_examples: LessonCodeExample[];
  read: boolean;
}

export type LessonView = ModuleLessonItem;

export interface ModuleExerciseSummary {
  id: string;
  order: number;
  unit?: string | null;
  unit_order?: number | null;
  title: string;
  difficulty: Difficulty;
  xp: number;
  status: ExerciseStatus | string;
  attempts_count: number;
  failed_attempts_count: number;
  best_score: number;
}

export interface ModuleCompletionCriteria {
  unlock_next_min_exercises: number;
  mastery_min_exercises: number;
  require_project_for_mastery: boolean;
}

export interface ModuleSandboxProfile {
  timeout_seconds: number;
  memory_limit_mb: number;
}

export interface ModuleDetailResponse {
  id: string;
  order: number;
  tier: string;
  title: string;
  subtitle: string;
  description: string;
  learning_objectives: string[];
  prerequisites: string[];
  completion_criteria: ModuleCompletionCriteria;
  sandbox_profile: ModuleSandboxProfile;
  is_unlocked: boolean;
  is_mastered: boolean;
  exercises_passed: number;
  exercises_total: number;
  unlock_requirement_min?: number | null;
  unlock_requirement_total?: number | null;
  unlock_requirement_module_title?: string | null;
  unlock_requirement_module_order?: number | null;
  lessons: ModuleLessonItem[];
  exercises: ModuleExerciseSummary[];
  project: ModuleExerciseSummary;
}

export interface LessonReadResponse {
  module_id: string;
  lesson_id: string;
  read: boolean;
  xp_awarded: number;
}

export interface ExerciseExample {
  input: string;
  output: string;
  explanation: string;
}

export interface PublicTestCase {
  id: string;
  name: string;
  test_code: string;
  hint_on_fail: string;
}

export interface ExerciseHint {
  level: number;
  text: string;
}

export interface ExerciseDetailResponse {
  id: string;
  module_id: string;
  order: number;
  unit?: string | null;
  unit_order?: number | null;
  title: string;
  learning_objective?: string | null;
  statement: string;
  context: string;
  difficulty: Difficulty;
  xp: number;
  concepts: string[];
  requirements: string[];
  starter_code: string;
  examples: ExerciseExample[];
  public_tests: PublicTestCase[];
  hidden_tests_count: number;
  evaluation_criteria: string[];
  unlocked_hints: ExerciseHint[];
  total_hints: number;
  status: ExerciseStatus | string;
  attempts_count: number;
  failed_attempts_count: number;
  hints_unlocked: number;
  best_score: number;
  last_code: string | null;
  solution_available: boolean;
  execution_mode?: 'module' | 'script';
}

export interface DraftSaveRequest {
  code: string;
}

export interface DraftSaveResponse {
  exercise_id: string;
  status: ExerciseStatus | string;
  last_code: string;
  updated_at: string;
}

export interface CodeExecutionRequest {
  code: string;
}

export interface RunResponse {
  passed: boolean;
  score: number;
  public_passed: number;
  public_total: number;
  stdout: string;
  stderr: string;
  error_type: string | null;
  execution_time_ms: number;
  timed_out: boolean;
  sandbox_engine: SandboxEngine | string;
  test_results: TestCaseResult[];
}

export type RunExerciseResponse = RunResponse;

export interface SubmissionResponse {
  id: string;
  exercise_id: string;
  passed: boolean;
  score: number;
  public_passed: number;
  public_total: number;
  hidden_passed: number;
  hidden_total: number;
  stdout: string;
  stderr: string;
  error_type: string | null;
  execution_time_ms: number;
  timed_out: boolean;
  sandbox_engine: SandboxEngine | string;
  test_results: TestCaseResult[];
  feedback: PedagogicalFeedbackData;
  xp_awarded: number;
  total_xp: number;
  level: number;
  level_title?: string;
  newly_unlocked_achievements: AchievementStatus[];
  newly_unlocked_modules: string[];
  newly_unlocked_module_id?: string | null;
  status: ExerciseStatus | string;
  attempts_count: number;
  failed_attempts_count: number;
  solution_available: boolean;
  created_at: string;
}

export interface HintUnlockResponse {
  hints_unlocked: number;
  hints: ExerciseHint[];
}

export type UnlockHintsResponse = HintUnlockResponse;

export interface SolutionResponse {
  exercise_id: string;
  reference_solution: string;
  solution_explanation: string;
}

export interface JsonBackupPayload {
  schema_version: string;
  exported_at: string;
  checksum_sha256: string;
  tables: Record<string, Array<Record<string, unknown>>>;
}

export interface SnapshotCreateRequest {
  notes?: string;
}

export type CreateSnapshotRequest = SnapshotCreateRequest;

export interface SnapshotInfo {
  id: string;
  filename: string;
  checksum_sha256: string;
  size_bytes: number;
  notes: string;
  created_at: string;
  exists_on_disk: boolean;
}

export type BackupSnapshotItem = SnapshotInfo;

export interface SnapshotsListResponse {
  snapshots: SnapshotInfo[];
}

export interface RestoreSummaryResponse {
  restored: boolean;
  source: BackupRestoreSource;
  safety_snapshot_id: string;
  checksum_sha256: string;
  table_counts: Record<string, number>;
  message: string;
}

export type RestoreResponse = RestoreSummaryResponse;

export interface TutorRequest {
  code?: string;
  question?: string;
  error_type?: string | null;
  stderr?: string;
}

export interface TutorResponse {
  exercise_id: string;
  source: 'ollama' | 'deterministic' | string;
  model: string;
  socratic_questions: string[];
  conceptual_explanation: string;
  next_step: string;
  related_concepts: Array<PedagogicalConceptCard | Record<string, unknown>>;
  fallback_reason?: string | null;
  error_category?: 'syntax' | 'logic' | 'runtime' | null;
  error_category_label?: string | null;
  beginner_mode?: boolean;
  mini_example?: BeginnerMiniExample | null;
  reinforcement_exercises?: ReinforcementExerciseItem[];
  hold_advancement?: boolean;
}

export interface PlaygroundFileItem {
  name: string;
  content: string;
}

export interface PlaygroundTemplateView {
  id: string;
  title: string;
  category: string;
  description: string;
  code: string;
  sample_files: PlaygroundFileItem[];
  timeout_seconds: number;
  memory_limit_mb: number;
}

export interface PlaygroundTemplatesResponse {
  templates: PlaygroundTemplateView[];
}

export interface PlaygroundRunRequest {
  code: string;
  timeout_seconds?: number;
  memory_limit_mb?: number;
  files?: PlaygroundFileItem[];
}

export type PlaygroundChartType = 'ecdf' | 'training_curve' | 'pareto' | 'bar';

export interface PlaygroundChartPoint {
  x: number | string;
  y: number;
  label?: string;
  pareto?: boolean;
}

export interface PlaygroundChartSeries {
  name: string;
  points: PlaygroundChartPoint[];
}

export interface PlaygroundChartMarker {
  label: string;
  x?: number;
  y?: number;
}

export interface PlaygroundChartPayload {
  id: string;
  type: PlaygroundChartType | string;
  title: string;
  x_label: string;
  y_label: string;
  series: PlaygroundChartSeries[];
  markers?: PlaygroundChartMarker[];
  sla_threshold?: PlaygroundChartMarker;
}

export interface PlaygroundRunResponse {
  ok: boolean;
  stdout: string;
  stderr: string;
  error_type: string | null;
  execution_time_ms: number;
  timed_out: boolean;
  sandbox_engine: SandboxEngine | string;
  mounted_files: string[];
  charts: PlaygroundChartPayload[];
}
