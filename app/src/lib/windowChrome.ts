// Traffic-light placement is owned by macOS via `trafficLightPosition` in
// tauri.conf.json. The values below MUST stay in sync with that config.
//
// What `trafficLightPosition` actually does (from tao's macOS source,
// `inset_traffic_lights` in src/platform_impl/macos/view.rs):
//   - Resizes the titlebar container to height = button_height (16) + y.
//   - Sets each button's `frame.origin.x = x + i * spacing`. The button's
//     y stays at the system default (~6 from the container bottom in
//     macOS bottom-left coords).
//   - The 12px coloured circle is centered within the 16px button frame.
//
// Working through the coordinate flip, the visible light center measured
// from the *window top* lands at y + 2, not y itself. Anything that needs
// to read as titlebar-aligned must center at TRAFFIC_LIGHT_Y + 2.
//
// Cluster width = 3 lights × 12px + 2 × 8px gaps = 52px, so the rightmost
// light ends at TRAFFIC_LIGHT_X + 52.
const TRAFFIC_LIGHT_X = 20;
const TRAFFIC_LIGHT_Y = 22;
const TRAFFIC_LIGHT_VISIBLE_CENTER_OFFSET = 2;
const TRAFFIC_LIGHT_CLUSTER_RIGHT = TRAFFIC_LIGHT_X + 52;

// Vertical space reserved at the top of the window for the macOS traffic
// lights and any titlebar-aligned controls.
export const TITLEBAR_HEIGHT = 52;

// Y-axis center of the macOS traffic lights, measured from the top of the
// window. Any control that should read as "part of the titlebar" must
// center on this y so it visually aligns with the lights.
export const TITLEBAR_CONTROL_CENTER_Y =
  TRAFFIC_LIGHT_Y + TRAFFIC_LIGHT_VISIBLE_CENTER_OFFSET;

// Sized to feel similar in weight to the 12px lights — the hit area is
// larger for accessibility, but the visible icon (rendered at 14px in
// App.tsx) reads as a peer of the lights, not larger.
export const SIDEBAR_TOGGLE_SIZE = 24;
export const SIDEBAR_TOGGLE_TOP =
  TITLEBAR_CONTROL_CENTER_Y - SIDEBAR_TOGGLE_SIZE / 2;
// 16px visual gap between the rightmost light and the toggle's left edge.
export const SIDEBAR_TOGGLE_LEFT = TRAFFIC_LIGHT_CLUSTER_RIGHT + 16;
