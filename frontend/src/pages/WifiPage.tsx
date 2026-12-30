import { useCallback, useEffect, useRef, useState } from "react";
import { Header } from "../components/layout/Header";
import { PageLayout } from "../components/layout/PageLayout";
import { useToast } from "../components/shared/Toast";
import { JoinProgress, type PendingJoin } from "../components/wifi/JoinProgress";
import { JoinResult } from "../components/wifi/JoinResult";
import { NetworkList } from "../components/wifi/NetworkList";
import { WifiStatusDisplay } from "../components/wifi/WifiStatus";
import {
  connectWifi,
  enableHotspot,
  forgetWifi,
  getWifiNetworks,
  getWifiStatus,
  isReachable,
  scanWifi,
} from "../api/wifi";
import { usePolling } from "../hooks/usePolling";
import type { WifiNetwork, WifiStatus } from "../types";

const POLL_MS = 2000;
const RESULT_SHOWN_FOR_S = 15 * 60;
// Phones may reload the page when they switch networks.
const PENDING_KEY = "wifi-pending-join";
const DISMISSED_KEY = "wifi-dismissed-join";

const PENDING_HASH = "#join=";

function loadPending(): PendingJoin | null {
  // Storage is per address, so a join followed to a new address is in the URL.
  if (location.hash.startsWith(PENDING_HASH)) {
    const passed = location.hash.slice(PENDING_HASH.length);
    localStorage.setItem(PENDING_KEY, decodeURIComponent(passed));
    history.replaceState(null, "", location.pathname);
  }
  const saved = localStorage.getItem(PENDING_KEY);
  return saved ? JSON.parse(saved) : null;
}

export function WifiPage() {
  const { showError } = useToast();
  const [status, setStatus] = useState<WifiStatus | null>(null);
  const [missedPolls, setMissedPolls] = useState(0);
  const [networks, setNetworks] = useState<WifiNetwork[] | null>(null);
  const [pending, setPendingState] = useState(loadPending);
  const [dismissed, setDismissed] = useState(() =>
    localStorage.getItem(DISMISSED_KEY),
  );
  const polling = useRef(false);

  const setPending = useCallback((join: PendingJoin | null) => {
    if (join) localStorage.setItem(PENDING_KEY, JSON.stringify(join));
    else localStorage.removeItem(PENDING_KEY);
    setPendingState(join);
  }, []);

  usePolling(async () => {
    if (polling.current) return;
    polling.current = true;
    try {
      const next = await getWifiStatus();
      setStatus(next);
      setMissedPolls(0);
      if (pending && !next.busy) setPending(null);
    } catch {
      setMissedPolls((n) => n + 1);
      // On the new network the Pi has a new address, but its name still works.
      if (
        pending &&
        pending.address !== location.origin &&
        (await isReachable(`${pending.address}/api/wifi/status`))
      ) {
        const passed = encodeURIComponent(JSON.stringify(pending));
        setPending(null);
        location.href = `${pending.address}/wifi${PENDING_HASH}${passed}`;
      }
    } finally {
      polling.current = false;
    }
  }, POLL_MS);

  const reachable = status !== null && missedPolls === 0;
  const idle = reachable && !status.busy;
  const currentSsid = status?.ssid ?? null;
  useEffect(() => {
    if (!idle) return;
    getWifiNetworks()
      .then(setNetworks)
      .catch(() => {});
  }, [idle, currentSsid]);

  async function run(action: () => Promise<void>) {
    try {
      await action();
      setStatus(await getWifiStatus());
    } catch (e) {
      showError(e instanceof Error ? e.message : "The Pi did not answer.");
    }
  }

  function handleConnect(ssid: string, password: string, hidden: boolean) {
    if (!status) return;
    run(async () => {
      const { id } = await connectWifi(ssid, password, hidden);
      setPending({
        id,
        ssid,
        startedAt: Date.now(),
        from: status,
        address: status.urls[0],
      });
    });
  }

  function dismissResult(id: string) {
    localStorage.setItem(DISMISSED_KEY, id);
    setDismissed(id);
  }

  const result = status?.last_join;
  const showResult =
    result &&
    result.id !== dismissed &&
    result.seconds_ago < RESULT_SHOWN_FOR_S;

  return (
    <>
      <Header title="WiFi Settings" backTo={{ label: "Back", path: "/" }} />
      <PageLayout>
        {pending ? (
          <JoinProgress join={pending} onStopWaiting={() => setPending(null)} />
        ) : (
          <>
            {showResult && (
              <JoinResult
                status={status}
                onDismiss={() => dismissResult(result.id)}
              />
            )}
            <WifiStatusDisplay
              status={status}
              unreachable={missedPolls > 1}
              onHotspot={() => run(enableHotspot)}
            />
            <NetworkList
              networks={networks}
              currentSsid={currentSsid}
              onHotspot={status?.mode === "hotspot"}
              disabled={!idle}
              scanning={status?.busy?.action === "scanning"}
              onConnect={handleConnect}
              onForget={(ssid) => run(() => forgetWifi(ssid))}
              onScan={() => run(scanWifi)}
            />
          </>
        )}
      </PageLayout>
    </>
  );
}
