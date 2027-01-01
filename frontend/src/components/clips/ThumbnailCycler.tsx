import { useRef, useCallback, useEffect, useState } from "react";

interface ThumbnailCyclerProps {
  snapshots: string[];
}

export function ThumbnailCycler({ snapshots }: ThumbnailCyclerProps) {
  const defaultIdx =
    snapshots.length > 1 ? snapshots.length - 2 : 0;
  // null while not cycling
  const [cycleIdx, setCycleIdx] = useState<number | null>(null);
  const snapshot = snapshots[cycleIdx ?? defaultIdx];
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const holdTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const canCycle = snapshots.length >= 2;

  const startCycling = useCallback(() => {
    if (!canCycle || intervalRef.current != null) return;
    setCycleIdx(0);
    intervalRef.current = setInterval(() => {
      setCycleIdx((idx) => ((idx ?? 0) + 1) % snapshots.length);
    }, 500);
  }, [snapshots.length, canCycle]);

  const stopCycling = useCallback(() => {
    if (holdTimerRef.current != null) clearTimeout(holdTimerRef.current);
    if (intervalRef.current != null) clearInterval(intervalRef.current);
    intervalRef.current = null;
    setCycleIdx(null);
  }, []);

  useEffect(() => {
    return () => {
      if (intervalRef.current != null) clearInterval(intervalRef.current);
      if (holdTimerRef.current != null) clearTimeout(holdTimerRef.current);
    };
  }, []);

  const handleTouchStart = useCallback(
    (e: React.TouchEvent) => {
      holdTimerRef.current = setTimeout(() => {
        e.preventDefault();
        startCycling();
      }, 200);
    },
    [startCycling],
  );

  return (
    <div
      className="relative pt-[56.25%] bg-black cursor-pointer"
      onMouseEnter={startCycling}
      onMouseLeave={stopCycling}
      onTouchStart={handleTouchStart}
      onTouchEnd={stopCycling}
      onTouchCancel={stopCycling}
    >
      <img
        src={snapshot && `/clips/snapshot/${snapshot}`}
        alt="Clip thumbnail"
        loading="lazy"
        className="absolute top-0 left-0 w-full h-full object-cover"
      />
    </div>
  );
}
