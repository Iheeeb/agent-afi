import { useEffect, useRef, useState } from "react";
import { ArrowUp, Loader2, Mic, Paperclip, Square } from "lucide-react";
import { api } from "../api";
import { encodeWav16k } from "../voice";

type Rec = { ctx: AudioContext; proc: ScriptProcessorNode; src: MediaStreamAudioSourceNode; stream: MediaStream;
  chunks: Float32Array[]; timer: number; tick: number };

export function Composer({ busy, onSend, onFile, maxSec, voixLocale, notify, inputRef }: {
  busy: boolean; onSend: (t: string) => void; onFile: (f: File) => void; maxSec: number; voixLocale: boolean;
  notify: (m: string) => void; inputRef: React.RefObject<HTMLTextAreaElement | null>;
}) {
  const [text, setText] = useState("");
  const [mic, setMic] = useState<null | "rec" | "trans">(null);
  const [duree, setDuree] = useState(0);
  const [niveau, setNiveau] = useState(0);
  const rec = useRef<Rec | null>(null);
  const file = useRef<HTMLInputElement>(null);

  useEffect(() => { const el = inputRef.current; if (el) { el.style.height = "auto"; el.style.height = `${Math.min(el.scrollHeight, 200)}px`; } }, [text, inputRef]);
  useEffect(() => () => { rec.current?.stream.getTracks().forEach((t) => t.stop()); }, []);

  const send = () => { if (text.trim() && !busy) { onSend(text.trim()); setText(""); } };

  const stop = async () => {
    const r = rec.current; if (!r) return;
    rec.current = null;
    clearTimeout(r.timer); clearInterval(r.tick);
    r.proc.disconnect(); r.src.disconnect(); r.stream.getTracks().forEach((t) => t.stop());
    const rate = r.ctx.sampleRate || 16000;
    await r.ctx.close().catch(() => {});
    if (r.chunks.reduce((a, c) => a + c.length, 0) < 800) { setMic(null); notify("Aucun son capté."); return; }
    setMic("trans");
    try {
      const fd = new FormData();
      fd.append("fichier", encodeWav16k(r.chunks, rate), "question.wav");
      fd.append("mode", "auto"); // langue détectée sur l'audio : pas de sélecteur
      const res = await api<{ texte?: string }>("/api/upload/voix", fd);
      // transcription affichée dans la saisie, modifiable, jamais envoyée seule
      if (res.texte) setText((t) => (t ? t + " " : "") + res.texte);
      notify(res.texte ? "Transcription prête : relisez puis envoyez." : "Aucun texte reconnu.");
    } catch (e) { notify(`Erreur : ${(e as Error).message}`); }
    setMic(null);
    inputRef.current?.focus();
  };

  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      const src = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);
      const chunks: Float32Array[] = [];
      const zero = ctx.createGain(); zero.gain.value = 0;
      proc.onaudioprocess = (ev) => chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
      src.connect(proc); proc.connect(zero); zero.connect(ctx.destination);
      const ana = ctx.createAnalyser(); ana.fftSize = 512; src.connect(ana);
      const buf = new Uint8Array(ana.fftSize); const t0 = Date.now();
      const tick = window.setInterval(() => {
        ana.getByteTimeDomainData(buf);
        let crete = 0; for (const v of buf) crete = Math.max(crete, Math.abs(v - 128));
        setNiveau(Math.min(100, Math.round(crete / 1.28))); setDuree(Math.floor((Date.now() - t0) / 1000));
      }, 100);
      const timer = window.setTimeout(stop, maxSec * 1000);
      rec.current = { ctx, proc, src, stream, chunks, timer, tick };
      setDuree(0); setNiveau(0); setMic("rec");
    } catch { notify("Microphone inaccessible ou refusé."); }
  };

  const micDispo = voixLocale && !!navigator.mediaDevices?.getUserMedia;
  return (
    <div className="mx-auto w-full max-w-3xl px-3 pb-3">
      <div className={`rounded-2xl border bg-surface shadow-sm transition-colors focus-within:border-accent ${mic === "rec" ? "border-orange-brule" : "border-line-strong"}`}>
        {mic && (
          <div role="status" aria-live="polite" className="flex items-center gap-3 border-b border-line px-4 py-2 text-sm">
            {mic === "rec" ? (
              <>
                <span className="relative flex size-2.5"><span className="absolute inline-flex size-full animate-ping rounded-full bg-orange opacity-60" /><span className="relative size-2.5 rounded-full bg-orange" /></span>
                <span>Enregistrement</span>
                <span className="tabular-nums text-muted">{Math.floor(duree / 60)}:{String(duree % 60).padStart(2, "0")} / {Math.floor(maxSec / 60)}:{String(maxSec % 60).padStart(2, "0")}</span>
                <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-3" aria-hidden>
                  <span className="block h-full rounded-full bg-vert transition-[width] duration-100" style={{ width: `${niveau}%` }} />
                </span>
              </>
            ) : <><Loader2 aria-hidden className="size-4 animate-spin" /> Transcription locale en cours…</>}
          </div>
        )}
        <label htmlFor="saisie" className="sr-only">Votre question</label>
        <textarea id="saisie" ref={inputRef} dir="auto" rows={1} value={text} placeholder="Posez votre question à Dali…"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
          className="block w-full resize-none bg-transparent px-4 pt-3 pb-1 text-[15px] text-ink placeholder:text-muted focus:outline-none" />
        <div className="flex items-center gap-1 px-2 pb-2">
          <input ref={file} type="file" accept=".pdf,.docx,.xlsx" className="hidden" aria-hidden tabIndex={-1}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
          <button type="button" aria-label="Joindre un fichier (PDF, DOCX, XLSX)" title="Joindre un fichier" onClick={() => file.current?.click()}
            className="rounded-lg p-2 text-muted hover:bg-surface-3 hover:text-ink"><Paperclip aria-hidden className="size-[18px]" /></button>
          <button type="button" aria-label={mic === "rec" ? "Arrêter et transcrire" : "Dicter la question (transcription locale)"} aria-pressed={mic === "rec"}
            title={micDispo ? "Dictée locale : l'audio ne quitte pas la machine" : "Dictée locale indisponible"}
            disabled={!micDispo || mic === "trans"} onClick={() => (mic === "rec" ? stop() : start())}
            className={`rounded-lg p-2 hover:bg-surface-3 disabled:opacity-40 ${mic === "rec" ? "text-orange" : "text-muted hover:text-ink"}`}>
            {mic === "rec" ? <Square aria-hidden className="size-[18px] fill-current" /> : <Mic aria-hidden className="size-[18px]" />}
          </button>
          <button type="button" aria-label="Envoyer" disabled={!text.trim() || busy} onClick={send}
            className="ms-auto rounded-xl bg-accent p-2 text-accent-ink transition-opacity hover:opacity-90 disabled:opacity-30">
            {busy ? <Loader2 aria-hidden className="size-[18px] animate-spin" /> : <ArrowUp aria-hidden className="size-[18px]" />}
          </button>
        </div>
      </div>
      <p className="mt-1.5 text-center text-xs text-muted">Dali peut se tromper : les chiffres viennent du code et des textes cités, vérifiez la source.</p>
    </div>
  );
}
