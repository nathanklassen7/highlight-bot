import { useEffect, useState, useRef } from "react";
import { useParams } from "react-router-dom";
import { Header } from "../components/layout/Header";
import { VideoPlayer } from "../components/viewer/VideoPlayer";
import { TrimControls } from "../components/viewer/TrimControls";
import { VideoDetails } from "../components/viewer/VideoDetails";
import { SessionInfo } from "../components/viewer/SessionInfo";
import { ClipActions } from "../components/viewer/ClipActions";
import { OtherClips } from "../components/viewer/OtherClips";
import { getSessions } from "../api/clips";
import type { Clip, Session } from "../types";

export function ViewClipPage() {
  const { "*": filename } = useParams();
  if (!filename) return <p>Clip not found</p>;
  // The key gives each clip a fresh player and trim range when following a
  // link from one clip to another.
  return <ViewClip key={filename} filename={filename} />;
}

function ViewClip({ filename }: { filename: string }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [clip, setClip] = useState<Clip | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [sessionIndex, setSessionIndex] = useState(0);

  useEffect(() => {
    getSessions().then((sessions) => {
      for (let i = 0; i < sessions.length; i++) {
        const found = sessions[i].find((c) => c.filename === filename);
        if (found) {
          setClip(found);
          setSession(sessions[i]);
          setSessionIndex(i);
          return;
        }
      }
    });
  }, [filename]);

  return (
    <>
      <Header
        title={filename}
        backTo={{ label: "Back to all clips", path: "/clips" }}
        maxWidth="max-w-7xl"
      />
      <main className="max-w-7xl mx-auto py-6 sm:px-6 lg:px-8">
        <div className="bg-white shadow rounded-lg overflow-hidden">
          <VideoPlayer ref={videoRef} filename={filename} />
          <div className="p-6">
            <TrimControls filename={filename} videoRef={videoRef} />
            {clip && (
              <div className="mt-6 grid grid-cols-1 md:grid-cols-2 gap-6">
                <VideoDetails
                  filename={clip.filename}
                  size={clip.size}
                  recorded={clip.created_at}
                  duration={clip.duration}
                />
                {session && (
                  <SessionInfo
                    sessionIndex={sessionIndex}
                    clipCount={session.length}
                  />
                )}
              </div>
            )}
            <ClipActions filename={filename} />
            {session && (
              <OtherClips session={session} currentFilename={filename} />
            )}
          </div>
        </div>
      </main>
    </>
  );
}
