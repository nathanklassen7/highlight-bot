import { useState, useCallback } from "react";
import { usePolling } from "../hooks/usePolling";
import { Header } from "../components/layout/Header";
import { PageLayout } from "../components/layout/PageLayout";
import { StatusIndicator } from "../components/home/StatusIndicator";
import { BotControls } from "../components/home/BotControls";
import { NavLinks } from "../components/home/NavLinks";
import { useBotStatus } from "../hooks/useBotStatus";

export function HomePage() {
  const { state, refresh } = useBotStatus();
  const [version, setVersion] = useState<{commit: string; status: string}>();
  const checkVersion = useCallback(async () => {
    try {
      const response = await fetch("/api/bot/version");
      if (response.ok) setVersion(await response.json());
    } catch {
      // Keep the last successful check while the bot restarts.
    }
  }, []);
  usePolling(checkVersion, 30000);

  return (
    <>
      <Header title="Highlight Bot" />
      <PageLayout>
        <div className="space-y-6">
          <StatusIndicator state={state} />
          <BotControls state={state} onAction={refresh} />
          <NavLinks />
          {version && (
            <p className="text-center text-xs text-gray-600">
              <code>{version.commit}</code> · {version.status}
            </p>
          )}
        </div>
      </PageLayout>
    </>
  );
}
