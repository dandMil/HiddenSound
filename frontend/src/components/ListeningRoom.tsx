import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { api, errorMessage } from '../api/client';
import type { RoomSpec } from '../types';
import { filename, newRoom, parseCues, reuseRoom } from './roomSettings';
import './ListeningRoom.css';

interface RoomProps {
  files: string[];
  busy: boolean;
  onBusyChange: (busy: boolean) => void;
}

function Player({ html, title, onBack }: { html: string; title: string; onBack: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [url, setUrl] = useState('');
  useEffect(() => {
    const src = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }));
    setUrl(src);
    dialog.current?.showModal();
    return () => URL.revokeObjectURL(src);
  }, [html]);

  return (
    <dialog className="room-player" ref={dialog} aria-label="Listening room" onClose={onBack}>
      <nav aria-label="Listening room actions">
        <button type="button" onClick={() => dialog.current?.close()}>‹ Back to setup</button>
        <a href={url} download={title + ' · Listening room.html'}>Save offline room</a>
      </nav>
      {url && <iframe title={title + ' listening room'} srcDoc={html} sandbox="allow-scripts"
        onLoad={e => e.currentTarget.focus()} />}
    </dialog>
  );
}

export function ListeningRoom({ files, busy, onBusyChange }: RoomProps) {
  const [spec, setSpec] = useState(() => newRoom(files));
  const [sections, setSections] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [html, setHtml] = useState<string>();
  const [error, setError] = useState('');
  const [preparing, setPreparing] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const update = (changes: Partial<RoomSpec>) => setSpec(prev => ({ ...prev, ...changes }));
  const editTrack = (index: number, changes: Partial<RoomSpec['tracks'][number]>) =>
    update({ tracks: spec.tracks.map((track, i) => i === index ? { ...track, ...changes } : track) });

  async function loadSettings(file: File) {
    setError('');
    try {
      const room = reuseRoom(await file.text(), files);
      setSections(room.cues?.map(([time, name]) => time + ' ' + name).join('\n') ?? '');
      setSpec(room);
      setLoaded(true);
    } catch (err) {
      setError(errorMessage(err, 'Could not read this room.json.'));
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError('');
    const save = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'save';
    try {
      const data = { ...spec, cues: parseCues(sections) };
      if (save) {
        const link = document.createElement('a');
        link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
        link.download = 'room.json';
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
        return;
      }
      onBusyChange(true);
      setPreparing(true);
      setHtml(await api.listeningRoom(data));
    } catch (err) {
      setError(errorMessage(err, 'Could not prepare this listening room.'));
    } finally {
      setPreparing(false);
      onBusyChange(false);
    }
  }

  return (
    <section className="room-setup">
      <h2>Listening room</h2>
      <p>Switch between versions at matched loudness. The last version opens selected.</p>
      <form onSubmit={submit}>
        <fieldset disabled={busy}>
          <label>Song title
            <input value={spec.title} required maxLength={160} onChange={e => update({ title: e.target.value })} />
          </label>
          {loaded && <p role="status">Setup loaded. Check each version label against its filename before listening.</p>}
          {spec.tracks.map((track, index) => (
            <div className="room-track" key={track.file}>
              <strong title={track.file}>{index + 1} · {filename(track.file)}</strong>
              <label>Key<input value={track.key} required maxLength={12}
                onChange={e => editTrack(index, { key: e.target.value })} /></label>
              <label>Version name<input value={track.name} required maxLength={160}
                onChange={e => editTrack(index, { name: e.target.value })} /></label>
              <label>Skip (s)<input type="number" min="0" step="any" required value={track.offset}
                onChange={e => editTrack(index, { offset: Number(e.target.value) })} /></label>
            </div>
          ))}
          <p>Use Skip to remove extra lead-in from playback. The room ends with the shortest take.</p>
          <label>Sections · optional
            <textarea rows={3} value={sections} placeholder={'0:00 Opening riff\n0:18 Verse\n1:08.5 Chorus'}
              onChange={e => setSections(e.target.value)} />
          </label>
          <details>
            <summary>Start, looping and listening notes</summary>
            <div className="room-times">
              <label>Start (s)<input type="number" min="0" step="any" required value={spec.start}
                onChange={e => update({ start: Number(e.target.value) })} /></label>
              <label>Length (s)<input type="number" min="1" max="600" step="any" placeholder="Automatic"
                value={spec.duration ?? ''} onChange={e => update({ duration: e.target.valueAsNumber || undefined })} />
              </label>
            </div>
            <label><input type="checkbox" checked={spec.loop}
              onChange={e => update({ loop: e.target.checked })} /> Open with the current section looped</label>
            <label><input type="checkbox" checked={spec.matchLoops}
              onChange={e => update({ matchLoops: e.target.checked })} /> Match loudness within each loop</label>
            <label>Subtitle<input value={spec.subtitle ?? ''} maxLength={500}
              onChange={e => update({ subtitle: e.target.value || undefined })} /></label>
            <label>Listening notes<textarea rows={3} maxLength={4000} value={spec.notes ?? ''}
              onChange={e => update({ notes: e.target.value || undefined })} /></label>
          </details>
          {error && <div className="error" role="alert">{error}</div>}
          <div className="room-actions">
            <button type="submit">{preparing ? 'Matching levels…' : 'Open listening room'}</button>
            <button type="submit" value="save">Save setup</button>
            <button type="button" onClick={() => input.current?.click()}>Load setup</button>
            <input hidden ref={input} type="file" accept=".json,application/json" onChange={e => {
              const file = e.target.files?.[0];
              if (file) void loadSettings(file);
              e.target.value = '';
            }} />
          </div>
          <p role="status">{preparing ? 'Measuring each version and building the player…' :
            'Save setup keeps paths and settings in room.json. For new takes, select them in the same order before loading a setup. Offline rooms include audio previews.'}</p>
        </fieldset>
      </form>
      {html && <Player html={html} title={spec.title} onBack={() => setHtml(undefined)} />}
    </section>
  );
}
