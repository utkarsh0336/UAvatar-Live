import { Icon } from "../../components/Icon";
import { fileUrl } from "../api";

/** One clip as it is stored: the picture above and its mask below. The mask cuts the teacher out of the green, and a light wall stands behind. */
export function Clip({ id, file, alt }: { id: string; file: string; alt: string }) {
  const picture = `url("${fileUrl(id, file)}")`;
  return (
    <span className={`st-shot st-clip ${file ? "" : "st-shot--none"}`} role="img" aria-label={alt}>
      {file ? <span style={{ backgroundImage: picture, maskImage: picture }} /> : <Icon name="user" size={28} />}
    </span>
  );
}
