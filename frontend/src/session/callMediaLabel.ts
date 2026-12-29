/** Label what the caller is actually getting, rather than the requested plan. */
export function liveMediaLabel(name: string, painted: boolean, status?: string): { title: string; detail: string } {
  if (status === "failed") return { title: "Live video unavailable", detail: `${name}’s video could not start or stopped. A still portrait is not live video.` };
  if (status === "voice") return { title: "Voice only · still portrait", detail: `You can hear ${name}, but the portrait is not animated.` };
  if (painted && (!status || status === "ready")) return { title: "Live animated video", detail: `${name}’s face is animated as the conversation happens.` };
  return { title: "Starting live video", detail: `${name}’s portrait is shown while the video connects. Live animation has not started yet.` };
}
