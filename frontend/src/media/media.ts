/** Media helpers: plain-language errors, device listing, and track cleanup. */

export type MediaKind = "microphone" | "camera";

export interface MediaProblem {
  title: string;
  detail: string;
  /** Short how-to-fix steps, shown as a list. */
  steps: string[];
  canRetry: boolean;
}

export function mediaSupported(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
}

export function describeMediaError(error: unknown, kind: MediaKind): MediaProblem {
  const name = (error as { name?: string } | null)?.name ?? "";
  const device = kind === "microphone" ? "microphone" : "camera";
  if (!window.isSecureContext) {
    return {
      title: `Your ${device} can only be used on a secure page`,
      detail: "Browsers allow camera and microphone access only on secure (https://) pages.",
      steps: ["Open UAvatar-Live from its https:// address."],
      canRetry: false,
    };
  }
  switch (name) {
    case "NotAllowedError":
    case "PermissionDeniedError":
    case "SecurityError":
      return {
        title: `${capitalize(device)} access is blocked`,
        detail: `Your browser or system settings are not letting this page use your ${device}. Nothing was recorded.`,
        steps: [
          "Select the lock or settings icon next to the address bar.",
          `Set ${capitalize(device)} to "Allow" for this site.`,
          `If it is already allowed, check your system privacy settings for ${device} access.`,
          "Then choose Try again.",
        ],
        canRetry: true,
      };
    case "NotFoundError":
    case "DevicesNotFoundError":
    case "OverconstrainedError":
      return {
        title: `No ${device} found`,
        detail: `We couldn't find a ${device}${name === "OverconstrainedError" ? " matching your selection" : ""}.`,
        steps: [`Connect a ${device}, or choose a different one, then try again.`],
        canRetry: true,
      };
    case "NotReadableError":
    case "TrackStartError":
    case "AbortError":
      return {
        title: `Your ${device} is busy or unavailable`,
        detail: `Another app or browser tab may be using it.`,
        steps: [`Close other apps that use the ${device}, then try again.`],
        canRetry: true,
      };
    default:
      return {
        title: `We couldn't start your ${device}`,
        detail: "Something unexpected went wrong while starting it.",
        steps: ["Try again. If it keeps happening, reload the page."],
        canRetry: true,
      };
  }
}

export function stopStream(stream: MediaStream | null | undefined): void {
  stream?.getTracks().forEach((t) => t.stop());
}

export async function listDevices(kind: MediaDeviceKind): Promise<MediaDeviceInfo[]> {
  if (!navigator.mediaDevices?.enumerateDevices) return [];
  const all = await navigator.mediaDevices.enumerateDevices();
  return all.filter((d) => d.kind === kind && d.deviceId !== "");
}

export function deviceLabel(d: MediaDeviceInfo, index: number, kind: MediaKind): string {
  return d.label || `${capitalize(kind)} ${index + 1}`;
}

function capitalize(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export const audioConstraints = (deviceId?: string): MediaTrackConstraints => ({
  ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
  echoCancellation: true,
  noiseSuppression: true,
  autoGainControl: true,
});

export const videoConstraints = (deviceId?: string): MediaTrackConstraints => ({
  ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
  width: { ideal: 640 },
  height: { ideal: 480 },
  facingMode: "user",
});
