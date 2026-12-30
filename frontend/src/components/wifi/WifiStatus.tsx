import { useState } from "react";
import type { WifiStatus as WifiStatusType } from "../../types";

interface WifiStatusProps {
  status: WifiStatusType | null;
  unreachable: boolean;
  onHotspot: () => void;
}

const busyLabels: Record<string, string> = {
  joining: "Joining a network...",
  hotspot: "Opening the hotspot...",
  scanning: "Scanning for networks...",
  forgetting: "Forgetting a network...",
  returning: "Looking for a saved network...",
};

export function WifiStatusDisplay({
  status,
  unreachable,
  onHotspot,
}: WifiStatusProps) {
  const [confirming, setConfirming] = useState(false);

  let content: React.ReactNode = "Checking...";
  if (unreachable) {
    content = (
      <span className="text-red-600">
        Can't reach the Pi. Check that your phone is on the same WiFi.
      </span>
    );
  } else if (status?.busy) {
    content = (
      <span className="text-yellow-600">
        {busyLabels[status.busy.action] ?? "Changing WiFi..."}
      </span>
    );
  } else if (status?.mode === "hotspot") {
    content = (
      <span className="text-yellow-600">Hotspot ({status.hotspot.ssid})</span>
    );
  } else if (status?.mode === "connected") {
    content = (
      <span className="text-green-600">Connected to {status.ssid}</span>
    );
  } else if (status) {
    content = <span className="text-red-600">Disconnected</span>;
  }

  const canSwitch = status && status.mode !== "hotspot" && !status.busy;

  return (
    <div className="mb-6 p-4 bg-white rounded-lg shadow-sm">
      <div className="flex justify-between items-center gap-3">
        <div>
          <span className="text-sm text-gray-500">Status:</span>
          <span className="ml-1 font-medium">{content}</span>
        </div>
        {canSwitch && !unreachable && !confirming && (
          <button
            onClick={() => setConfirming(true)}
            className="px-3 py-1.5 text-sm bg-yellow-500 text-white rounded hover:bg-yellow-600 shrink-0"
          >
            Switch to Hotspot
          </button>
        )}
      </div>
      {status && confirming && status.mode !== "hotspot" && (
        <div className="mt-3 text-sm space-y-3">
          <p>
            The Pi will leave this network and have no internet. To reach it,
            connect your phone to <strong>{status.hotspot.ssid}</strong>{" "}
            (password <strong>{status.hotspot.password}</strong>) and open{" "}
            <strong>{status.urls[0]}</strong>.
          </p>
          <div className="flex gap-3">
            <button
              onClick={onHotspot}
              disabled={!canSwitch}
              className="px-3 py-1.5 bg-yellow-500 text-white rounded hover:bg-yellow-600 disabled:opacity-50"
            >
              Switch
            </button>
            <button
              onClick={() => setConfirming(false)}
              className="px-3 py-1.5 border border-gray-300 rounded"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
