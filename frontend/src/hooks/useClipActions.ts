import { useState } from "react";
import { deleteClip, shareClipFile } from "../api/clips";

export function useClipActions(
  filename: string,
  label: string,
  onDeleted: () => void,
) {
  const [sharing, setSharing] = useState(false);

  async function handleShare() {
    setSharing(true);
    try {
      await shareClipFile(filename);
    } catch (e: unknown) {
      if (e instanceof Error && e.name !== "AbortError") {
        alert(
          'Sharing not available over HTTP. To save to Camera Roll, long-press the video and tap "Save to Photos".',
        );
      }
    } finally {
      setSharing(false);
    }
  }

  async function handleDelete() {
    if (!confirm(`Delete ${label}?`)) return;
    const data = await deleteClip(filename);
    if (data.status === "ok") {
      onDeleted();
    } else {
      alert("Error: " + (data.error ?? "Unknown error"));
    }
  }

  return { sharing, handleShare, handleDelete };
}
