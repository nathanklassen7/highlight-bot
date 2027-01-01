import type { WifiStatus } from "../../types";

interface JoinResultProps {
  status: WifiStatus;
  onDismiss: () => void;
}

export function JoinResult({ status, onDismiss }: JoinResultProps) {
  const result = status.last_join;
  if (!result) return null;

  const tone = result.ok
    ? "bg-green-50 border-green-200 text-green-900"
    : "bg-red-50 border-red-200 text-red-900";

  return (
    <div className={`mb-6 p-4 border rounded-lg ${tone}`} role="alert">
      <div className="flex justify-between gap-3">
        <h2 className="font-semibold">
          {result.ok
            ? `The Pi joined ${result.ssid}`
            : `The Pi could not join ${result.ssid}`}
        </h2>
        <button onClick={onDismiss} className="text-sm underline shrink-0">
          Dismiss
        </button>
      </div>
      {result.message && <p className="mt-1 text-sm">{result.message}</p>}
      {result.ok && (
        <p className="mt-1 text-sm">
          From now on, open the Pi at <strong>{status.urls[0]}</strong>
          {status.urls[1] && (
            <>
              {" "}
              or <strong>{status.urls[1]}</strong>
            </>
          )}
          .
        </p>
      )}
      {!result.ok && result.now_on && (
        <p className="mt-1 text-sm">
          It is back on <strong>{result.now_on}</strong>.
        </p>
      )}
    </div>
  );
}
