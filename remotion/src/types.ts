export interface WordTimestamp {
  word: string;
  start: number; // seconds
  end: number;   // seconds
}

export interface TikTokVideoProps {
  /** Path or URL to the background video clip (mp4). */
  videoSrc: string;
  /** Path or URL to the voiceover audio (mp3/wav). */
  audioSrc: string;
  /** Word-level timestamps from Whisper. */
  words: WordTimestamp[];
  /** Total duration of the composition in seconds. */
  durationSeconds: number;
  /** Words per caption line. Default: 4 */
  wordsPerLine?: number;
}
