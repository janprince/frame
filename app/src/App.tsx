import { useState } from "react";
import { Film } from "lucide-react";
import { UploadPage } from "@/pages/UploadPage";
import { ProcessingPage } from "@/pages/ProcessingPage";
import { SettingsDialog } from "@/components/SettingsDialog";

export default function App() {
  const [jobId, setJobId] = useState<string | null>(null);

  return (
    <div className="flex h-full flex-col">
      {/*
        macOS traffic lights sit at ~x=10..70 on the window surface. With
        titleBarStyle=Overlay we draw under them, so we pad the *left* of the
        header past that region before showing our own brand mark. The right
        side has no native controls, so standard padding is fine there.
      */}
      <header
        data-tauri-drag-region
        className="flex h-11 shrink-0 items-center justify-between border-b border-border bg-panel/80 pl-[84px] pr-3 backdrop-blur"
      >
        <div
          data-tauri-drag-region
          className="flex items-center gap-2 text-sm font-semibold"
        >
          <Film className="h-4 w-4 text-accent" />
          ClipForge
        </div>
        <SettingsDialog />
      </header>
      <main className="flex-1 overflow-y-auto">
        {jobId ? (
          <ProcessingPage jobId={jobId} onNew={() => setJobId(null)} />
        ) : (
          <UploadPage onJobStarted={(id) => setJobId(id)} />
        )}
      </main>
    </div>
  );
}
