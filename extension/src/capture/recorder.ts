import { type Draft, createDraft, saveDraft, clearDraft, draft } from "./store";
const MAX_BYTES = 250 * 1024 * 1024;
const MAX_MS = 3600000;

// The offscreen document owns every live resource. The worker can go to sleep.
export class Recorder {
  private stream?: MediaStream;
  private context?: AudioContext;
  private analyzer?: AnalyserNode;
  private recorder?: MediaRecorder;
  private next = 0;
  private writes = Promise.resolve();
  private timer?: ReturnType<typeof setTimeout>;
  private ending?: Promise<void>;
  private skip = false;
  private overflow = false;
  private stoppedAt = 0;
  private signalStopped!: () => void;
  private finalChunk = new Promise<void>((resolve) => {
    this.signalStopped = resolve;
  });
  constructor(
    public data: Draft,
    private ended: () => void,
    private loginMarker: string,
  ) {}
  private release() {
    clearTimeout(this.timer);
    this.stream?.getTracks().forEach((t) => t.stop());
    if (this.context && this.context.state !== "closed")
      void this.context.close();
    this.analyzer = undefined;
  }
  async start(streamId: string, expires: number) {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: false,
        audio: {
          mandatory: {
            chromeMediaSource: "tab",
            chromeMediaSourceId: streamId,
          },
        } as MediaTrackConstraints,
      });
      const track = this.stream.getAudioTracks()[0];
      if (!track || track.readyState !== "live")
        throw Error("No live tab audio.");
      this.context = new AudioContext();
      const input = this.context.createMediaStreamSource(this.stream);
      input.connect(this.context.destination);
      this.analyzer = this.context.createAnalyser();
      this.analyzer.fftSize = 256;
      input.connect(this.analyzer);
      await this.context.resume();
      this.recorder = new MediaRecorder(this.stream, {
        mimeType: "audio/webm;codecs=opus",
        audioBitsPerSecond: 128000,
      });
      await createDraft(this.data);
      this.recorder.ondataavailable = (e) => this.chunk(e.data);
      this.recorder.onerror = () =>
        void this.stop("The recorder reported an error.");
      track.onended = () => void this.stop("The source audio ended.");
      this.stream.addEventListener(
        "inactive",
        () => void this.stop("The tab stream ended."),
      );
      this.recorder.onstop = () => {
        this.signalStopped();
        if (!this.ending) void this.stop("The tab stopped sending audio.");
      };
      this.recorder.start(1000);
      const lifetime = expires - Date.now();
      this.timer = setTimeout(
        () =>
          void this.stop(
            lifetime < MAX_MS
              ? "Your login expired. Sign in again to review."
              : undefined,
          ),
        Math.max(0, Math.min(lifetime, MAX_MS - 2000)),
      );
    } catch (e) {
      this.release();
      await clearDraft(this.data).catch(() => {});
      throw e;
    }
  }
  private chunk(blob: Blob) {
    if (this.skip || this.overflow || !blob.size) return;
    if (
      this.data.bytes + blob.size > MAX_BYTES ||
      Date.now() - this.data.started > MAX_MS
    ) {
      this.overflow = true;
      this.data.reason =
        "The recording reached a limit. Review the saved portion.";
      void this.stop(this.data.reason);
      return;
    }
    const index = this.next++;
    this.data.bytes += blob.size;
    this.data.elapsed = Math.min(
      MAX_MS,
      (this.stoppedAt || Date.now()) - this.data.started,
    );
    const snapshot = { ...this.data };
    this.writes = this.writes
      .then(async () => {
        if (!this.skip) await saveDraft(snapshot, { index, blob });
      })
      .catch(() => {
        this.skip = true;
        this.data.reason =
          "Storage is full. Only earlier audio could be saved.";
        void this.stop(this.data.reason);
      });
    if (this.data.bytes >= MAX_BYTES - 1024 * 1024)
      void this.stop("The file size limit is near.");
  }
  status() {
    let level = 0;
    if (this.analyzer) {
      const values = new Uint8Array(this.analyzer.fftSize);
      this.analyzer.getByteTimeDomainData(values);
      level = Math.min(
        1,
        Math.sqrt(
          values.reduce((sum, v) => sum + (v - 128) ** 2, 0) / values.length,
        ) / 48,
      );
    }
    return {
      ...this.data,
      loginMarker: this.loginMarker,
      level,
      elapsed: Math.min(MAX_MS, Date.now() - this.data.started),
    };
  }
  stop(reason?: string, discard = false) {
    this.ending ??= Promise.resolve().then(async () => {
      this.stoppedAt = Date.now();
      if (discard) this.skip = true;
      const rec = this.recorder;
      try {
        if (rec && rec.state !== "inactive") rec.stop();
        this.release();
        // A source can become inactive before its final dataavailable event.
        // Keep the document alive until stop, but never hang on a broken stream.
        let timeout: ReturnType<typeof setTimeout> | undefined;
        const finalized = await Promise.race([
          this.finalChunk.then(() => true),
          new Promise<boolean>((resolve) => {
            timeout = setTimeout(() => resolve(false), 3000);
          }),
        ]);
        clearTimeout(timeout);
        if (!finalized) {
          this.overflow = true;
          this.data.reason =
            "Final audio was interrupted. Check the saved portion.";
        }
        await this.writes;
        if (discard) {
          await clearDraft(this.data);
          return;
        }
        this.data.reason = this.data.reason || reason;
        this.data.state =
          this.data.reason || !this.data.bytes ? "incomplete" : "ready";
        if (this.skip) {
          // A failed chunk write may have incremented the in-memory byte count.
          // Preserve only committed metadata, and mark the recovery incomplete.
          const committed = await draft(this.data.owner);
          if (committed?.id === this.data.id) {
            this.data = {
              ...committed,
              state: "incomplete",
              reason: this.data.reason || "Some audio could not be saved.",
            };
            // If storage is still full, recover() will mark the durable
            // recording incomplete when the worker next opens it.
            await saveDraft(this.data).catch(() => {});
          }
        } else await saveDraft(this.data);
      } finally {
        this.release();
        this.ended();
      }
    });
    return this.ending;
  }
}
