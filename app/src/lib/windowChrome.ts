// Traffic-light placement is owned by macOS via `trafficLightPosition` in
// tauri.conf.json. The values below MUST stay in sync with that config.
//
// Empirically, Tauri's `trafficLightPosition.y` specifies the visible
// *center* of the close button (not the top of the button frame), so we
// use TRAFFIC_LIGHT_Y directly as the control center y — no half-diameter
// offset. The cluster spans TRAFFIC_LIGHT_X (left edge of the leftmost
// light's bounding box) to TRAFFIC_LIGHT_X + 52 (3 lights × 12px + 2 ×
// 8px gaps).
const TRAFFIC_LIGHT_X = 20;
const TRAFFIC_LIGHT_Y = 22;
const TRAFFIC_LIGHT_CLUSTER_RIGHT = TRAFFIC_LIGHT_X + 52;

// Vertical space reserved at the top of the window for the macOS traffic
// lights and any titlebar-aligned controls.
export const TITLEBAR_HEIGHT = 52;

// Y-axis center of the macOS traffic lights, measured from the top of the
// window. Any control that should read as "part of the titlebar" must
// center on this y so it visually aligns with the lights.
export const TITLEBAR_CONTROL_CENTER_Y = TRAFFIC_LIGHT_Y;

// Sized to feel similar in weight to the 12px lights — the hit area is
// larger for accessibility, but the visible icon (rendered at 14px in
// App.tsx) reads as a peer of the lights, not larger.
export const SIDEBAR_TOGGLE_SIZE = 24;
export const SIDEBAR_TOGGLE_TOP =
  TITLEBAR_CONTROL_CENTER_Y - SIDEBAR_TOGGLE_SIZE / 2;
// 16px visual gap between the rightmost light and the toggle's left edge.
export const SIDEBAR_TOGGLE_LEFT = TRAFFIC_LIGHT_CLUSTER_RIGHT + 16;
