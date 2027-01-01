export interface Clip {
  id: string;
  filename: string;
  path: string;
  size: number;
  created_at: string;
  resolution_preset: string | null;
  duration: number | null;
  snapshots: string[];
}

export type Session = Clip[];

export interface ConfigField {
  key: string;
  label: string;
  type: "int" | "float" | "bool";
  value: number | boolean | null;
}

export interface ConfigData {
  fields: ConfigField[];
  presets: string[];
  current_preset: string | null;
  timeout_hours: number | null;
}

export interface WifiJoinResult {
  id: string;
  ssid: string;
  ok: boolean;
  reason: string | null;
  message: string | null;
  /** Network the Pi ended up on, or null if it could not recover. */
  now_on: string | null;
  seconds_ago: number;
}

export interface WifiStatus {
  mode: "hotspot" | "connected" | "disconnected";
  ssid: string | null;
  urls: string[];
  hotspot: { ssid: string; password: string };
  busy: { action: string; ssid: string | null } | null;
  last_join: WifiJoinResult | null;
}

export interface WifiNetwork {
  ssid: string;
  /** Null for a saved network that the last scan did not see. */
  signal: number | null;
  security: "open" | "password" | "enterprise" | "unsupported" | null;
  saved: boolean;
}

export type BotState = "IDLE" | "RECORDING" | "SAVING" | "unknown";
