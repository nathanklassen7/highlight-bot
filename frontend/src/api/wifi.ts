import type { WifiNetwork, WifiStatus } from "../types";

// The Pi drops off the network while it switches, so requests must give up
// quickly instead of hanging until the browser's own timeout.
const TIMEOUT_MS = 4000;
const SCAN_TIMEOUT_MS = 35000;

async function request<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs = TIMEOUT_MS,
): Promise<T> {
  const res = await fetch(`/api/wifi/${path}`, {
    ...options,
    signal: AbortSignal.timeout(timeoutMs),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error ?? "The Pi could not do that.");
  return body;
}

function post<T>(path: string, body: object = {}): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function getWifiStatus(): Promise<WifiStatus> {
  return request("status");
}

export function getWifiNetworks(): Promise<WifiNetwork[]> {
  return request("networks", {}, SCAN_TIMEOUT_MS);
}

export function connectWifi(
  ssid: string,
  password: string,
  hidden: boolean,
): Promise<{ id: string }> {
  return post("connect", { ssid, password, hidden });
}

export async function scanWifi(): Promise<void> {
  await post("scan");
}

export async function enableHotspot(): Promise<void> {
  await post("hotspot");
}

export async function forgetWifi(ssid: string): Promise<void> {
  await post("forget", { ssid });
}

/** True if something answers at this address, even from another origin. */
export async function isReachable(url: string): Promise<boolean> {
  try {
    await fetch(url, {
      mode: "no-cors",
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return true;
  } catch {
    return false;
  }
}
