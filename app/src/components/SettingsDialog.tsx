import { type ReactNode, useEffect, useState } from "react";
import { Gear, Check } from "@phosphor-icons/react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Segmented, type SegmentedOption } from "@/components/ui/segmented";
import {
  getSettings,
  updateSettings,
  type LLMProvider,
  type ProviderSettings,
} from "@/lib/api";
import {
  ANTHROPIC_KEY,
  OPENAI_KEY,
  getStoredProvider,
  setSecret,
  setStoredProvider,
} from "@/lib/secrets";

interface SettingsDialogProps {
  /** Custom trigger element (e.g. a rail button). Falls back to a gear icon. */
  trigger?: ReactNode;
}

const PROVIDERS: readonly SegmentedOption<LLMProvider>[] = [
  { value: "openai", label: "OpenAI", hint: "gpt-4o-mini" },
  { value: "anthropic", label: "Anthropic", hint: "claude-haiku-4-5" },
  { value: "heuristic", label: "Offline", hint: "Keyword-only, no API key" },
];

export function SettingsDialog({ trigger }: SettingsDialogProps = {}) {
  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState<ProviderSettings | null>(null);

  const [provider, setProvider] = useState<LLMProvider>(
    () => getStoredProvider() ?? "openai",
  );
  const [openaiKey, setOpenaiKey] = useState("");
  const [anthropicKey, setAnthropicKey] = useState("");

  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setSaved(false);
    setError(null);
    getSettings()
      .then((s) => {
        setLoaded(s);
        setProvider(s.llm_provider);
      })
      .catch((e) => setError(String(e)));
  }, [open]);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const payload: Parameters<typeof updateSettings>[0] = {
        llm_provider: provider,
      };
      // Only send a key when the user actually typed one — preserves the
      // existing key across edits that only changed the provider.
      if (openaiKey.trim()) payload.openai_api_key = openaiKey.trim();
      if (anthropicKey.trim()) payload.anthropic_api_key = anthropicKey.trim();
      const next = await updateSettings(payload);
      // Persist for next launch: keys to the Keychain, provider to localStorage.
      setStoredProvider(provider);
      if (openaiKey.trim()) await setSecret(OPENAI_KEY, openaiKey.trim());
      if (anthropicKey.trim()) await setSecret(ANTHROPIC_KEY, anthropicKey.trim());
      setLoaded(next);
      setOpenaiKey("");
      setAnthropicKey("");
      setSaved(true);
      setTimeout(() => {
        setOpen(false);
        setSaved(false);
      }, 700);
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  }

  const needsKey =
    (provider === "openai" && !loaded?.has_openai_key && !openaiKey.trim()) ||
    (provider === "anthropic" &&
      !loaded?.has_anthropic_key &&
      !anthropicKey.trim());

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {trigger ?? (
          <Button variant="ghost" size="icon" aria-label="Settings">
            <Gear className="h-3.5 w-3.5" />
          </Button>
        )}
      </DialogTrigger>
      <DialogContent>
        <DialogTitle className="text-lg font-semibold tracking-tight text-text">
          Settings
        </DialogTitle>
        <DialogDescription className="mt-1 text-sm text-text-muted">
          Pick a scoring provider. Keys are kept in memory by the local
          sidecar — they never touch disk.
        </DialogDescription>

        <div className="mt-5 space-y-5">
          <div className="space-y-2">
            <label className="text-[11px] font-medium uppercase tracking-wider text-text-subtle">
              Provider
            </label>
            <Segmented
              value={provider}
              options={PROVIDERS}
              onChange={setProvider}
            />
          </div>

          {provider === "openai" && (
            <KeyField
              label="OpenAI API Key"
              placeholder="sk-..."
              value={openaiKey}
              onChange={setOpenaiKey}
              hasStored={!!loaded?.has_openai_key}
            />
          )}

          {provider === "anthropic" && (
            <KeyField
              label="Anthropic API Key"
              placeholder="sk-ant-..."
              value={anthropicKey}
              onChange={setAnthropicKey}
              hasStored={!!loaded?.has_anthropic_key}
            />
          )}

          {provider === "heuristic" && (
            <p className="rounded-md border border-border bg-bg p-3 text-xs text-text-muted">
              Scores segments with a keyword-based heuristic. No API key
              required; ranking quality is lower than the LLM providers.
            </p>
          )}

          {error && (
            <div className="rounded-md border border-error/40 bg-error/10 p-3 text-xs text-error">
              {error}
            </div>
          )}
        </div>

        <div className="mt-6 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button onClick={save} disabled={saving || needsKey}>
            {saved ? (
              <>
                <Check className="h-3.5 w-3.5" weight="bold" />
                Saved
              </>
            ) : saving ? (
              "Saving…"
            ) : (
              "Save"
            )}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function KeyField({
  label,
  placeholder,
  value,
  onChange,
  hasStored,
}: {
  label: string;
  placeholder: string;
  value: string;
  onChange: (v: string) => void;
  hasStored: boolean;
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label className="text-[11px] font-medium uppercase tracking-wider text-text-subtle">
          {label}
        </label>
        {hasStored && !value && (
          <span className="text-[10px] uppercase tracking-wider text-text-muted">
            Key set ✓
          </span>
        )}
      </div>
      <input
        type="password"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={hasStored ? "•••••••• (leave blank to keep)" : placeholder}
        className="w-full rounded-md border border-border bg-bg px-3 py-2 text-sm text-text placeholder:text-text-subtle focus:border-accent focus:outline-none"
      />
    </div>
  );
}
