import { useCallback } from "react";
import { Header } from "../components/layout/Header";
import { SessionSection } from "../components/clips/SessionSection";
import { useBulkDelete } from "../hooks/useBulkDelete";
import { useClipsSocket } from "../hooks/useClipsSocket";
import { getSessions } from "../api/clips";
import { countClips, totalSize } from "../utils/clips";

export function ClipsPage() {
  const { sessions, setSessions } = useClipsSocket();

  const reload = useCallback(() => {
    getSessions().then(setSessions);
  }, [setSessions]);

  const { deleting, bulkDelete } = useBulkDelete(reload);
  const allClips = sessions.flat();

  return (
    <>
      <Header
        title="Video Clips Browser"
        backTo={{ label: "Home", path: "/" }}
        maxWidth="max-w-7xl"
      />
      <main className="max-w-7xl mx-auto py-6 sm:px-6 lg:px-8">
        {allClips.length > 0 && (
          <div className="px-4 flex items-center justify-between">
            <p className="text-sm text-gray-500">
              {countClips(allClips)} &middot; {totalSize(allClips)}
            </p>
            <button
              onClick={() =>
                bulkDelete(
                  allClips,
                  allClips.length === 1
                    ? "Delete the only clip?"
                    : `Delete all ${countClips(allClips)}?`,
                )
              }
              disabled={deleting}
              className="inline-flex items-center justify-center min-h-11 px-4 border border-transparent text-sm font-medium rounded-md text-white bg-red-600 hover:bg-red-700 disabled:opacity-50"
            >
              {deleting ? "Deleting..." : "Delete all"}
            </button>
          </div>
        )}
        {sessions.map((session, i) => (
          <SessionSection
            key={i}
            session={session}
            index={i}
            deleting={deleting}
            onBulkDelete={bulkDelete}
            onClipDeleted={reload}
          />
        ))}
        {sessions.length === 0 && (
          <p className="text-center text-gray-500 py-12">No clips yet.</p>
        )}
      </main>
    </>
  );
}
