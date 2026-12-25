import { fileUrl, type Avatar } from "../api";
import { Shot, type OpenPage } from "../ui";

export interface PageProps {
  avatar: Avatar;
  open: OpenPage;
}
export const running = (a: Pick<Avatar, "state">) => a.state === "checking" || a.state === "training";
/** The name in a sentence, also while there is none yet. */
export const called = (a: Avatar) => a.name || "your avatar";
export const Face = ({ avatar, alt = "" }: { avatar: { id: string; face: string }; alt?: string }) => <Shot url={fileUrl(avatar.id, avatar.face)} alt={alt} />;
