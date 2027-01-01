import { useState } from "react";
import { deleteClips } from "../api/clips";
import { useToast } from "../components/shared/Toast";
import { countClips } from "../utils/clips";
import type { Clip } from "../types";

export function useBulkDelete(onDone: () => void) {
  const { showSuccess } = useToast();
  const [deleting, setDeleting] = useState(false);

  async function bulkDelete(clips: Clip[], question: string) {
    // Taken from what is on screen now, so a clip saved from here on is kept.
    const ids = clips.map((c) => c.id);
    if (!confirm(`${question}\n\nThis can't be undone.`)) return;

    setDeleting(true);
    try {
      const { deleted, failed, error } = await deleteClips(ids);
      if (!deleted || !failed) {
        alert(`Nothing was deleted: ${error ?? "unknown error"}`);
      } else if (failed.length > 0) {
        alert(
          `Deleted ${deleted.length} of ${countClips(ids)}. ` +
            `${countClips(failed)} couldn't be deleted and ${failed.length === 1 ? "is" : "are"} still in the list.\n\n` +
            failed[0].error,
        );
      } else {
        const gone = ids.length - deleted.length;
        showSuccess(
          `Deleted ${countClips(deleted)}` +
            (gone > 0 ? ` (${gone} already gone)` : ""),
        );
      }
    } catch {
      alert(
        "Lost the connection to the Pi. Check the list to see which clips are left.",
      );
    } finally {
      setDeleting(false);
      onDone();
    }
  }

  return { deleting, bulkDelete };
}
