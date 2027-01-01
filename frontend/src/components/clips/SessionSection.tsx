import { ClipCard } from "./ClipCard";
import { zipUrl } from "../../api/clips";
import { countClips, totalSize } from "../../utils/clips";
import type { Clip, Session } from "../../types";

interface SessionSectionProps {
  session: Session;
  index: number;
  deleting: boolean;
  onBulkDelete: (clips: Clip[], question: string) => void;
  onClipDeleted: () => void;
}

export function SessionSection({
  session,
  index,
  deleting,
  onBulkDelete,
  onClipDeleted,
}: SessionSectionProps) {
  return (
    <div>
      <div className="bg-gray-100 p-4 my-4 rounded-lg border-l-4 border-blue-500 sm:flex sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold text-gray-900">
            Session {index + 1}
          </h2>
          <p className="text-sm text-gray-500">
            {countClips(session)} &middot; {totalSize(session)}
          </p>
        </div>
        <div className="mt-3 sm:mt-0 grid grid-cols-2 gap-3">
          <a
            href={zipUrl(session)}
            download
            className="inline-flex items-center justify-center min-h-11 px-4 border border-gray-300 text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50"
          >
            Download zip
          </a>
          <button
            onClick={() =>
              onBulkDelete(
                session,
                `Delete session ${index + 1} with ${countClips(session)}?`,
              )
            }
            disabled={deleting}
            className="inline-flex items-center justify-center min-h-11 px-4 border border-red-300 text-sm font-medium rounded-md text-red-700 bg-white hover:bg-red-50 disabled:opacity-50"
          >
            {deleting ? "Deleting..." : "Delete session"}
          </button>
        </div>
      </div>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(300px,1fr))] gap-4 px-4">
        {session.map((clip) => (
          <ClipCard
            key={clip.filename}
            clip={clip}
            onDeleted={onClipDeleted}
          />
        ))}
      </div>
    </div>
  );
}
