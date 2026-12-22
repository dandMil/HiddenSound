import type { RoomSpec } from '../types';

export const filename = (path: string) => path.split(/[/\\]/).pop() || path;

export function newRoom(files: string[]): RoomSpec {
  const tracks = files.map((file, i) => ({
    file, key: String.fromCharCode(65 + i), offset: 0,
    name: filename(file).replace(/\.[^.]+$/, '').slice(0, 160),
  }));
  return { title: tracks[0].name, tracks, start: 0, loop: false, matchLoops: true };
}

export function parseCues(text: string): RoomSpec['cues'] {
  if (!text.trim()) return undefined;
  let last = -1;
  return text.trim().split(/\n+/).map((line, index) => {
    const match = line.trim().match(/^(?:(\d+):)?(\d+(?:\.\d+)?)\s+(.+)$/);
    if (!match || (match[1] && Number(match[2]) >= 60))
      throw new Error('Use a time and section name on each line, such as 1:08.5 Chorus.');
    const time = Number(match[1] || 0) * 60 + Number(match[2]);
    if (!Number.isFinite(time) || (index === 0 ? time !== 0 : time <= last))
      throw new Error('Start the first section at zero and list the sections in order.');
    last = time;
    return [time, match[3]];
  });
}

// Apply saved settings to the current selection. Imported paths never select files.
export function reuseRoom(text: string, files: string[]): RoomSpec {
  const saved = JSON.parse(text);
  if (typeof saved?.title !== 'string' || !Array.isArray(saved.tracks) || saved.tracks.length !== files.length)
    throw new Error('Choose a room.json with the same number of versions as your selection.');
  // A saved review may be reopened using Select All, which sorts by filename.
  // Only restore its original order if all selected paths still match uniquely.
  const original = saved.tracks.map((track: { file?: string } | null) => track?.file);
  const sameFiles = new Set(original).size === files.length && files.every(f => original.includes(f));
  const ordered = sameFiles ? [...files].sort((a, b) => original.indexOf(a) - original.indexOf(b)) : files;
  const tracks = ordered.map((file, i) => {
    const track = saved.tracks[i];
    if (typeof track?.key !== 'string' || typeof track.name !== 'string' ||
        !Number.isFinite(track.offset ?? 0)) throw new Error('Check the saved version names and offsets.');
    return { file, key: track.key, name: track.name, offset: track.offset ?? 0 };
  });
  const cues = saved.cues;
  if (cues != null && (!Array.isArray(cues) || cues.some(c =>
    !Array.isArray(c) || !Number.isFinite(c[0]) || typeof c[1] !== 'string')))
    throw new Error('Check the saved section times and names.');
  return {
    title: saved.title, tracks, cues,
    subtitle: typeof saved.subtitle === 'string' ? saved.subtitle : undefined,
    notes: typeof saved.notes === 'string' ? saved.notes : undefined,
    duration: Number.isFinite(saved.duration) ? saved.duration : undefined,
    start: Number.isFinite(saved.start) ? saved.start : 0,
    loop: saved.loop === true, matchLoops: saved.matchLoops !== false,
  };
}
