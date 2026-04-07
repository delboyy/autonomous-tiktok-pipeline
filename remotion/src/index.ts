import { registerRoot } from "remotion";
import { RemotionRoot } from "./Root";

registerRoot(RemotionRoot);

export { RemotionRoot } from "./Root";
export { TikTokVideo } from "./TikTokVideo";
export type { TikTokVideoProps, WordTimestamp } from "./types";
