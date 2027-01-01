import { useState } from "react";
import type { WifiNetwork } from "../../types";

interface NetworkListProps {
  networks: WifiNetwork[] | null;
  currentSsid: string | null;
  onHotspot: boolean;
  disabled: boolean;
  scanning: boolean;
  onConnect: (ssid: string, password: string, hidden: boolean) => void;
  onForget: (ssid: string) => void;
  onScan: () => void;
}

const OTHER = Symbol("other");

export function NetworkList({
  networks,
  currentSsid,
  onHotspot,
  disabled,
  scanning,
  onConnect,
  onForget,
  onScan,
}: NetworkListProps) {
  const [open, setOpen] = useState<string | typeof OTHER | null>(null);
  const others = networks?.filter((n) => n.ssid !== currentSsid);

  return (
    <div className="bg-white rounded-lg shadow-sm overflow-hidden mb-6">
      <div className="p-4 flex justify-between items-center">
        <h2 className="text-lg font-semibold">Choose a network</h2>
        <button
          onClick={onScan}
          disabled={disabled}
          className="text-sm text-blue-600 disabled:opacity-50"
        >
          {scanning ? "Scanning..." : "Scan again"}
        </button>
      </div>
      {onHotspot && (
        <p className="px-4 pb-3 text-xs text-gray-500">
          Scanning closes the hotspot for about 15 seconds. Your phone may need
          to connect to it again.
        </p>
      )}
      {!others && <p className="px-4 pb-4 text-sm text-gray-500">Loading...</p>}
      {others?.length === 0 && (
        <p className="px-4 pb-4 text-sm text-gray-500">No networks found.</p>
      )}
      <ul className="divide-y divide-gray-200 border-t border-gray-200">
        {others?.map((network) => (
          <li key={network.ssid}>
            <NetworkRow
              network={network}
              open={open === network.ssid}
              onToggle={() =>
                setOpen(open === network.ssid ? null : network.ssid)
              }
              disabled={disabled}
              onConnect={(password) => onConnect(network.ssid, password, false)}
              onForget={() => onForget(network.ssid)}
            />
          </li>
        ))}
        <li>
          <button
            onClick={() => setOpen(open === OTHER ? null : OTHER)}
            aria-expanded={open === OTHER}
            className="w-full p-4 text-left font-medium text-blue-600"
          >
            Other network...
          </button>
          {open === OTHER && (
            <OtherNetworkForm disabled={disabled} onConnect={onConnect} />
          )}
        </li>
      </ul>
    </div>
  );
}

function signalLabel(signal: number | null) {
  if (signal === null) return "Not in range";
  if (signal >= 60) return "Strong";
  return signal >= 35 ? "Fair" : "Weak";
}

interface NetworkRowProps {
  network: WifiNetwork;
  open: boolean;
  onToggle: () => void;
  disabled: boolean;
  onConnect: (password: string) => void;
  onForget: () => void;
}

function NetworkRow({
  network,
  open,
  onToggle,
  disabled,
  onConnect,
  onForget,
}: NetworkRowProps) {
  const [newPassword, setNewPassword] = useState(false);
  const { security, saved } = network;
  const unsupported = security === "enterprise" || security === "unsupported";

  const details = [
    signalLabel(network.signal),
    saved && "Saved",
    security === "open" && "No password",
    security === "enterprise" && "Needs a username, not supported",
    security === "unsupported" && "Not supported",
  ].filter(Boolean);

  return (
    <>
      <button
        onClick={onToggle}
        disabled={unsupported}
        aria-expanded={open}
        className="w-full p-4 text-left flex justify-between items-center gap-3 disabled:opacity-50"
      >
        <span className="font-medium break-all">{network.ssid}</span>
        <span className="text-xs text-gray-500 shrink-0">
          {details.join(" · ")}
        </span>
      </button>
      {open && (
        <div className="px-4 pb-4 space-y-3">
          {(saved && !newPassword) || security === "open" ? (
            <ConnectButton disabled={disabled} onClick={() => onConnect("")} />
          ) : (
            <PasswordForm disabled={disabled} onConnect={onConnect} />
          )}
          {saved && (
            <div className="flex justify-between text-sm">
              {security !== "open" ? (
                <button
                  onClick={() => setNewPassword(!newPassword)}
                  className="text-blue-600"
                >
                  {newPassword
                    ? "Use the saved password"
                    : "Enter a new password"}
                </button>
              ) : (
                <span />
              )}
              <button
                onClick={onForget}
                disabled={disabled}
                className="text-red-600 disabled:opacity-50"
              >
                Forget
              </button>
            </div>
          )}
        </div>
      )}
    </>
  );
}

const inputClass =
  "w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500";

function PasswordForm({
  disabled,
  onConnect,
}: {
  disabled: boolean;
  onConnect: (password: string) => void;
}) {
  const [password, setPassword] = useState("");
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        onConnect(password);
      }}
    >
      <PasswordField value={password} onChange={setPassword} autoFocus />
      <ConnectButton disabled={disabled || !password} />
    </form>
  );
}

function OtherNetworkForm({
  disabled,
  onConnect,
}: Pick<NetworkListProps, "disabled" | "onConnect">) {
  const [ssid, setSsid] = useState("");
  const [password, setPassword] = useState("");
  return (
    <form
      className="px-4 pb-4 space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        // Phone keyboards add a space after an autocompleted word.
        onConnect(ssid.trim(), password, true);
      }}
    >
      <input
        type="text"
        aria-label="Network name"
        placeholder="Network name"
        value={ssid}
        onChange={(e) => setSsid(e.target.value)}
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        className={inputClass}
      />
      <PasswordField
        value={password}
        onChange={setPassword}
        placeholder="Password (leave blank if none)"
      />
      <ConnectButton disabled={disabled || !ssid.trim()} />
      <p className="text-xs text-gray-500">
        Use this for hidden networks and ones that are not in the list. Capital
        letters matter.
      </p>
    </form>
  );
}

function PasswordField({
  value,
  onChange,
  placeholder = "Password",
  autoFocus = false,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  autoFocus?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="relative">
      <input
        type={visible ? "text" : "password"}
        aria-label="Password"
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoFocus={autoFocus}
        autoComplete="off"
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        className={`${inputClass} pr-16`}
      />
      <button
        type="button"
        onClick={() => setVisible(!visible)}
        className="absolute inset-y-0 right-3 text-sm text-blue-600"
      >
        {visible ? "Hide" : "Show"}
      </button>
    </div>
  );
}

function ConnectButton({
  disabled,
  onClick,
}: {
  disabled: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      type={onClick ? "button" : "submit"}
      onClick={onClick}
      disabled={disabled}
      className="w-full px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
    >
      Connect
    </button>
  );
}
