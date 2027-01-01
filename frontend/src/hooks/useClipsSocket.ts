import { useEffect, useState } from "react";
import socket from "../api/socket";
import { getSessions } from "../api/clips";
import type { Session } from "../types";

export function useClipsSocket() {
  const [sessions, setSessions] = useState<Session[]>([]);

  useEffect(() => {
    function refresh() {
      getSessions().then(setSessions);
    }

    function onUpdate(data: string) {
      setSessions(JSON.parse(data));
    }

    refresh();
    socket.on("clips_update", onUpdate);
    // Updates sent while disconnected (phone asleep, bot restarted) are lost.
    socket.on("connect", refresh);
    return () => {
      socket.off("clips_update", onUpdate);
      socket.off("connect", refresh);
    };
  }, []);

  return { sessions, setSessions };
}
