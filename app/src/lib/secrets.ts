// Persistent secret storage. API keys live in the macOS Keychain (via Tauri
// commands in src-tauri/src/lib.rs); the non-secret provider choice lives in
// localStorage. On startup `bootstrapSidecarSettings` re-pushes the stored key
// to the in-memory Python sidecar so the user enters it only once.

import { invoke } from "@tauri-apps/api/core";
import { updateSettings, type LLMProvider, type UpdateSettingsPayload } from "@/lib/api";

export const OPENAI_KEY = "openai_api_key";
export const ANTHROPIC_KEY = "anthropic_api_key";
const PROVIDER_KEY = "clipforge.provider";

function hasTauri(): boolean {
  return typeof (window as any).__TAURI_INTERNALS__ !== "undefined";
}

export async function getSecret(key: string): Promise<string | null> {
  if (!hasTauri()) return null;
  try {
    return (await invoke<string | null>("get_secret", { key })) ?? null;
  } catch {
    return null;
  }
}

export async function setSecret(key: string, value: string): Promise<void> {
  if (!hasTauri()) return;
  await invoke("set_secret", { key, value });
}

export async function deleteSecret(key: string): Promise<void> {
  if (!hasTauri()) return;
  try {
    await invoke("delete_secret", { key });
  } catch {
    /* nothing stored — ignore */
  }
}

export function getStoredProvider(): LLMProvider | null {
  try {
    return (localStorage.getItem(PROVIDER_KEY) as LLMProvider | null) ?? null;
  } catch {
    return null;
  }
}

export function setStoredProvider(provider: LLMProvider): void {
  try {
    localStorage.setItem(PROVIDER_KEY, provider);
  } catch {
    /* private mode — non-fatal */
  }
}

/**
 * Re-hydrate the sidecar's in-memory settings from persisted values on launch.
 * The sidecar forgets keys on restart; this pushes the Keychain copy back so
 * the provider is ready without the user re-entering anything.
 */
export async function bootstrapSidecarSettings(): Promise<void> {
  if (!hasTauri()) return;
  const [openai, anthropic] = await Promise.all([
    getSecret(OPENAI_KEY),
    getSecret(ANTHROPIC_KEY),
  ]);
  const payload: UpdateSettingsPayload = {};
  const provider = getStoredProvider();
  if (provider) payload.llm_provider = provider;
  if (openai) payload.openai_api_key = openai;
  if (anthropic) payload.anthropic_api_key = anthropic;
  if (Object.keys(payload).length === 0) return;
  try {
    await updateSettings(payload);
  } catch {
    /* sidecar not ready / offline — Settings dialog can re-push later */
  }
}
