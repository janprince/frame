"""Pydantic models shared across the API and services."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class AspectRatio(str, Enum):
    vertical = "9:16"
    square = "1:1"
    landscape = "16:9"


class ClipLength(str, Enum):
    # Ranges (min-max, seconds). The AI keeps complete thoughts intact
    # within the band, so clips land at natural lengths instead of being
    # padded/truncated to an exact count. `auto` widens the band to the
    # full short-form range.
    auto = "auto"
    s15_30 = "15-30"
    s30_60 = "30-60"
    s60_90 = "60-90"


class CaptionMode(str, Enum):
    # Static captions — one phrase per screen, no per-word emphasis.
    normal = "normal"
    # Word-by-word highlighted captions timed to the speaker.
    highlighted = "highlighted"


class VerticalTemplate(str, Enum):
    # Existing edge-to-edge centre crop.
    full_frame = "full_frame"
    # Black title band, contained landscape video, captions in the lower band.
    teaching = "teaching"
    # A restrained inset portrait crop on a dark canvas.
    focus = "focus"
    # Video-led upper frame with a dedicated caption panel below.
    editorial = "editorial"
    # White hook band with a tall social-safe crop and captions on picture.
    social_focus = "social_focus"


# Upper bound on how many clips a single job will return, whatever the
# requested count. Long lectures yield many strong moments; 10 is a practical
# ceiling for a "pick the ones you like" grid.
MAX_CLIPS = 10


class ClipCount(str, Enum):
    # How many clips to surface. `auto` lets the model return as many genuinely
    # strong, standalone clips as it finds (capped at MAX_CLIPS). The numeric
    # values request that many of the best. Stored as strings to match the rest
    # of the wire format (see ClipLength); parse via `ClipConfig.clip_count_value`.
    auto = "auto"
    c3 = "3"
    c5 = "5"
    c8 = "8"
    c10 = "10"


class FontFamily(str, Enum):
    montserrat = "montserrat"
    inter = "inter"
    poppins = "poppins"
    # "system" defers to the OS default (SF Pro on macOS). Safe fallback when
    # bundled font files are missing.
    system = "system"


class CaptionSize(str, Enum):
    responsive_small = "responsive_small"
    responsive_medium = "responsive_medium"
    responsive_large = "responsive_large"


class CaptionCase(str, Enum):
    uppercase = "uppercase"
    sentence = "sentence"


class CaptionAccent(str, Enum):
    gold = "gold"
    yellow = "yellow"
    cyan = "cyan"
    white = "white"


class CaptionBackground(str, Enum):
    none = "none"
    translucent = "translucent"


class CaptionPosition(str, Enum):
    bottom = "bottom"
    center = "center"
    top = "top"


# Backwards-compatible alias: older API callers still send `caption_style`.
# Nothing in the new renderer reads it, but keeping the symbol avoids
# breaking `from clipforge.models import CaptionStyle` imports in third-party
# code. Remove once all clients are on the new schema.
class CaptionStyle(str, Enum):
    bold_viral = "bold_viral"
    clean_minimal = "clean_minimal"
    highlight_keywords = "highlight_keywords"
    subtle_professional = "subtle_professional"


class CropMode(str, Enum):
    center = "center"
    # Reserved for future implementations. The API and models already accept
    # these; the rendering pipeline falls back to center crop until the
    # corresponding detectors are wired in.
    face = "face"
    smart = "smart"


class ClipConfig(BaseModel):
    aspect_ratio: AspectRatio = AspectRatio.vertical
    clip_length: ClipLength = ClipLength.auto
    clip_count: ClipCount = ClipCount.auto
    caption_mode: CaptionMode = CaptionMode.normal
    vertical_template: VerticalTemplate = VerticalTemplate.full_frame
    font_family: FontFamily = FontFamily.montserrat
    caption_size: CaptionSize = CaptionSize.responsive_medium
    caption_position: CaptionPosition = CaptionPosition.bottom
    caption_case: CaptionCase = CaptionCase.uppercase
    caption_accent: CaptionAccent = CaptionAccent.gold
    caption_background: CaptionBackground = CaptionBackground.none
    # When False the video is rendered without burned captions and a `.srt`
    # file is written alongside it for external editing.
    burn_captions: bool = True
    crop_mode: CropMode = CropMode.center
    # Legacy field — kept so older request bodies don't 422. Not consumed by
    # the new captions pipeline.
    caption_style: CaptionStyle | None = None

    @property
    def target_range(self) -> tuple[int, int] | None:
        """Inclusive (min_seconds, max_seconds) for the requested length band.

        None for 'auto' — callers fall back to their own default window
        (typically 15–60s). Everything else is derived from the enum's
        string value, e.g. `"30-60" → (30, 60)`.
        """
        if self.clip_length == ClipLength.auto:
            return None
        lo, hi = self.clip_length.value.split("-", 1)
        return int(lo), int(hi)

    @property
    def clip_count_value(self) -> int | None:
        """Requested clip count, or None for 'auto' (model decides, ≤ MAX_CLIPS).

        Callers treat None as "return up to MAX_CLIPS of whatever is strong";
        an int is the exact number of best clips to keep (clamped to MAX_CLIPS).
        """
        if self.clip_count == ClipCount.auto:
            return None
        return min(int(self.clip_count.value), MAX_CLIPS)

    @property
    def resolution(self) -> tuple[int, int]:
        """(width, height) for the selected aspect ratio."""
        return {
            AspectRatio.vertical: (1080, 1920),
            AspectRatio.square: (1080, 1080),
            AspectRatio.landscape: (1920, 1080),
        }[self.aspect_ratio]


class LLMProvider(str, Enum):
    openai = "openai"
    anthropic = "anthropic"
    heuristic = "heuristic"  # no LLM — keyword-only scoring


class JobState(str, Enum):
    queued = "queued"
    extracting_audio = "extracting_audio"
    transcribing = "transcribing"
    segmenting = "segmenting"
    scoring = "scoring"
    rendering = "rendering"
    done = "done"
    error = "error"


class Word(BaseModel):
    start: float
    end: float
    text: str


class TranscriptSegment(BaseModel):
    """A Whisper-level segment (raw output, before our own grouping)."""
    start: float
    end: float
    text: str
    words: list[Word] = Field(default_factory=list)


class Segment(BaseModel):
    """A ClipForge-grouped segment: candidate clip (15–60s)."""
    id: str
    start: float
    end: float
    text: str
    words: list[Word] = Field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.end - self.start


class ClipScore(BaseModel):
    id: str
    score: float = Field(ge=0, le=100)
    reasons: list[str] = Field(default_factory=list)
    # Context-completeness verdict from the validator. When `standalone` is
    # False the clip requires prior context to make sense and should be
    # discarded before rendering. `completeness` (0–100) is a finer-grained
    # rating of how self-contained the clip feels.
    standalone: bool = True
    completeness: float = Field(default=50.0, ge=0, le=100)
    # Short, faithful editorial title for title-bearing vertical templates.
    # It is generated from the selected teaching, never from external context.
    hook_title: str = ""
    # One-sentence articulation of the teaching's central point. This forces
    # the selector to verify that a picked span actually says something whole.
    core_point: str = ""


class Clip(BaseModel):
    id: str
    start: float
    end: float
    text: str
    score: float
    reasons: list[str] = Field(default_factory=list)
    hook_title: str = ""
    preview_path: str | None = None
    download_path: str | None = None
    # Sidecar subtitle file (`.srt`). Written whenever `burn_captions=False`
    # so the user can import the clip into another editor and keep the
    # captions. None when captions were burned in directly.
    subtitle_path: str | None = None
    # Snapshot of the config used to render this clip, so a detail view can
    # show "style used" and the regenerate endpoint knows the baseline.
    config: ClipConfig | None = None


class JobEvent(BaseModel):
    ts: float
    state: JobState
    message: str = ""


class Job(BaseModel):
    id: str
    state: JobState = JobState.queued
    progress: float = 0.0
    source_path: str
    config: ClipConfig = Field(default_factory=ClipConfig)
    events: list[JobEvent] = Field(default_factory=list)
    transcript: list[TranscriptSegment] = Field(default_factory=list)
    segments: list[Segment] = Field(default_factory=list)
    clips: list[Clip] = Field(default_factory=list)
    error: str | None = None


class CreateJobRequest(BaseModel):
    path: str
    config: ClipConfig = Field(default_factory=ClipConfig)


class UpdateClipRangeRequest(BaseModel):
    """Manual source-relative boundaries for one already-selected clip."""

    start: float = Field(ge=0)
    end: float = Field(gt=0)


class UpdateSettingsRequest(BaseModel):
    llm_provider: LLMProvider | None = None
    openai_api_key: str | None = None
    openai_model: str | None = None
    anthropic_api_key: str | None = None
    anthropic_model: str | None = None
    whisper_model: str | None = None
