import { useEffect, useState } from "react";
import type { WifiStatus } from "../../types";

const GIVE_UP_AFTER_S = 180;

export interface PendingJoin {
  id: string;
  ssid: string;
  startedAt: number;
  /** Where the Pi was when the join started, which is where a failure returns it. */
  from: Pick<WifiStatus, "mode" | "ssid" | "hotspot">;
  /** Address that works on any network the Pi joins. */
  address: string;
}

interface JoinProgressProps {
  join: PendingJoin;
  onStopWaiting: () => void;
}

export function JoinProgress({ join, onStopWaiting }: JoinProgressProps) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const overdue = now - join.startedAt > GIVE_UP_AFTER_S * 1000;
  const { hotspot } = join.from;
  const fallback =
    join.from.mode === "connected" && join.from.ssid
      ? join.from.ssid
      : hotspot.ssid;

  return (
    <div className="bg-white rounded-lg shadow-sm p-4 mb-6 space-y-4">
      <h2
        className={`text-lg font-semibold ${overdue ? "" : "pulse"}`}
        role="status"
      >
        {overdue
          ? "The Pi has not answered yet"
          : `Joining ${join.ssid}...`}
      </h2>
      <p className="text-sm text-gray-600">
        Your phone will lose its connection to the Pi for a moment. This is
        normal. Keep this page open.
      </p>
      <ol className="list-decimal pl-5 space-y-3 text-sm text-gray-800">
        <li>
          Connect your phone to <strong>{join.ssid}</strong>. This page finds
          the Pi there by itself. If it does not, open{" "}
          <a href={`${join.address}/wifi`} className="text-blue-600 underline">
            {join.address}
          </a>
          .
        </li>
        <li>
          If joining fails, the Pi goes back to <strong>{fallback}</strong>{" "}
          within about 2 minutes. Connect your phone to it
          {fallback === hotspot.ssid && (
            <>
              {" "}
              (password <strong>{hotspot.password}</strong>)
            </>
          )}{" "}
          and this page shows the reason.
        </li>
        {overdue && (
          <li>
            If you find the Pi on neither, unplug it and plug it back in. If it
            has no internet, it opens <strong>{hotspot.ssid}</strong> after it
            starts.
          </li>
        )}
      </ol>
      {overdue && (
        <button
          onClick={onStopWaiting}
          className="w-full px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
        >
          Stop waiting
        </button>
      )}
    </div>
  );
}
