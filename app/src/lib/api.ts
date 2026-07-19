// Typed client for the FastAPI sidecar. The base URL is resolved lazily via a
// Tauri command that returns whatever port the sidecar captured on stdout.

import { invoke } from "@tauri-apps/api/core";

export type JobState =
  | "queued"
  | "extracting_audio"
  | "transcribing"
  | "segmenting"
  | "scoring"
  | "rendering"
  | "done"
  | "error";

export type AspectRatio = "9:16" | "1:1" | "16:9";
export type ClipLength = "auto" | "15-30" | "30-60" | "60-90";
// "auto" lets the AI return as many strong clips as the talk holds (max 10);
// a number requests exactly that many of the best.
export type ClipCount = "auto" | "3" | "5" | "8" | "10";
export type CaptionMode = "normal" | "highlighted";
export type VerticalTemplate =
  | "full_frame"
  | "teaching"
  | "focus"
  | "editorial"
  | "social_focus";
export type FontFamily = "montserrat" | "inter" | "poppins" | "system";
export type CaptionSize =
  | "responsive_small"
  | "responsive_medium"
  | "responsive_large";
export type CaptionPosition = "bottom" | "center" | "top";
export type CaptionCase = "uppercase" | "sentence";
export type CaptionAccent = "gold" | "yellow" | "cyan" | "white";
export type CaptionBackground = "none" | "translucent";
export type CropMode = "center" | "face" | "smart";

export interface OutputConfig {
  aspect_ratio: AspectRatio;
  clip_length: ClipLength;
  clip_count: ClipCount;
  caption_mode: CaptionMode;
  vertical_template: VerticalTemplate;
  font_family: FontFamily;
  caption_size: CaptionSize;
  caption_position: CaptionPosition;
  caption_case: CaptionCase;
  caption_accent: CaptionAccent;
  caption_background: CaptionBackground;
  burn_captions: boolean;
  crop_mode: CropMode;
}

export const DEFAULT_CONFIG: OutputConfig = {
  aspect_ratio: "9:16",
  clip_length: "auto",
  clip_count: "auto",
  caption_mode: "normal",
  vertical_template: "full_frame",
  font_family: "montserrat",
  caption_size: "responsive_medium",
  caption_position: "bottom",
  caption_case: "uppercase",
  caption_accent: "gold",
  caption_background: "none",
  burn_captions: true,
  crop_mode: "center",
};

export interface Clip {
  id: string;
  start: number;
  end: number;
  text: string;
  score: number;
  reasons: string[];
  hook_title: string;
  preview_path: string | null;
  download_path: string | null;
  subtitle_path: string | null;
  config: OutputConfig | null;
}

export interface Word {
  start: number;
  end: number;
  text: string;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
  words: Word[];
}

export interface JobEvent {
  ts: number;
  state: JobState;
  message: string;
}

export interface Job {
  id: string;
  state: JobState;
  progress: number;
  source_path: string;
  config: OutputConfig;
  events: JobEvent[];
  transcript: TranscriptSegment[];
  clips: Clip[];
  error: string | null;
}

let cachedBase: string | null = null;

async function waitForHealth(base: string, timeoutMs = 15_000) {
  // Bridges the small gap between the sidecar printing CLIPFORGE_PORT and
  // uvicorn actually accepting connections.
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`${base}/healthz`);
      if (res.ok) return;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`sidecar at ${base} never became healthy`);
}

export async function apiBase(): Promise<string> {
  if (cachedBase) return cachedBase;
  // In dev without Tauri (pure browser), default to localhost:8765 for `uvicorn` runs.
  if (typeof (window as any).__TAURI_INTERNALS__ === "undefined") {
    cachedBase = "http://127.0.0.1:8765";
    return cachedBase;
  }
  const url = await invoke<string>("get_api_url");
  await waitForHealth(url);
  cachedBase = url;
  return cachedBase;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const base = await apiBase();
  const res = await fetch(`${base}${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export type LLMProvider = "openai" | "anthropic" | "heuristic";

export interface ProviderSettings {
  llm_provider: LLMProvider;
  openai_model: string;
  anthropic_model: string;
  whisper_model: string;
  has_openai_key: boolean;
  has_anthropic_key: boolean;
}

export interface UpdateSettingsPayload {
  llm_provider?: LLMProvider;
  openai_api_key?: string | null;
  openai_model?: string;
  anthropic_api_key?: string | null;
  anthropic_model?: string;
}

export function getSettings() {
  return req<ProviderSettings>("/settings");
}

export function updateSettings(payload: UpdateSettingsPayload) {
  return req<{ ok: boolean } & ProviderSettings>("/settings", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createJob(path: string, config: OutputConfig = DEFAULT_CONFIG) {
  return req<Job>("/jobs", {
    method: "POST",
    body: JSON.stringify({ path, config }),
  });
}

export function getJob(id: string) {
  return req<Job>(`/jobs/${id}`);
}

export async function clipFileUrl(jobId: string, idx: number): Promise<string> {
  const base = await apiBase();
  return `${base}/jobs/${jobId}/clips/${idx}/file`;
}

export async function clipSubtitlesUrl(
  jobId: string,
  idx: number,
): Promise<string> {
  const base = await apiBase();
  return `${base}/jobs/${jobId}/clips/${idx}/subtitles`;
}

export async function sourceFileUrl(jobId: string): Promise<string> {
  const base = await apiBase();
  return `${base}/jobs/${jobId}/source`;
}

export async function exportFcpxmlUrl(jobId: string): Promise<string> {
  const base = await apiBase();
  return `${base}/jobs/${jobId}/export/fcpxml`;
}

export async function exportEdlUrl(jobId: string): Promise<string> {
  const base = await apiBase();
  return `${base}/jobs/${jobId}/export/edl`;
}

export async function exportMarkersCsvUrl(jobId: string): Promise<string> {
  const base = await apiBase();
  return `${base}/jobs/${jobId}/export/markers.csv`;
}

export function regenerateClip(
  jobId: string,
  idx: number,
  config: OutputConfig,
): Promise<Clip> {
  return req<Clip>(`/jobs/${jobId}/clips/${idx}/regenerate`, {
    method: "POST",
    body: JSON.stringify(config),
  });
}

export function updateClipRange(
  jobId: string,
  idx: number,
  start: number,
  end: number,
): Promise<Clip> {
  return req<Clip>(`/jobs/${jobId}/clips/${idx}/range`, {
    method: "POST",
    body: JSON.stringify({ start, end }),
  });
}
