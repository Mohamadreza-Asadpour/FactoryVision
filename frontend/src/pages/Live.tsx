/**
 * Live Inspection — the showcase page.
 * Modes: simulated conveyor loop (~2 fps via /api/camera/next-frame +
 * /api/camera/inspect-frame with live.inspected WS events), image upload,
 * video upload and webcam. Canvas overlay draws detections scaled from the
 * original 640x480 frame coordinates.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Camera,
  CircleStop,
  Cpu,
  Film,
  Image as ImageIcon,
  Monitor,
  Play,
  ScanLine,
  Timer,
  TriangleAlert,
  Upload,
  Video as VideoIcon,
  Zap,
  type LucideIcon,
} from 'lucide-react';
import {
  getCameraStatus,
  getNextFrame,
  getProductTypes,
  inspectFrame,
  inspectImage,
  inspectVideo,
} from '@/api/client';
import { ApiError } from '@/api/client';
import type {
  InspectionEvent,
  InspectionImageResult,
  Measurements,
  ProductType,
  VideoInspectionSummary,
} from '@/api/types';
import { useWsEvents } from '@/api/useWebSocket';
import { PageContainer } from '@/components/Layout';
import { Panel } from '@/components/Panel';
import { StatCard } from '@/components/StatCard';
import { Badge, EngineBadge, ResultBadge } from '@/components/Badge';
import { BBoxOverlay, type OverlayDetection } from '@/components/BBoxOverlay';
import { ResultBanner } from '@/components/ResultBanner';
import { SeverityChip } from '@/components/SeverityChip';
import { EmptyState } from '@/components/EmptyState';
import { Spinner } from '@/components/Spinner';
import { fmtConfidence, fmtMs, fmtTime, shortId } from '@/utils/format';
import { useAuth } from '@/store/auth';

type Mode = 'simulated' | 'image' | 'video' | 'webcam';

const SIM_INTERVAL_MS = 500; // ~2 fps
const WEBCAM_INTERVAL_MS = 800;
const MAX_CONSECUTIVE_FAILURES = 3;

function normalizeDetections(ev: InspectionEvent): OverlayDetection[] {
  if (ev.detections !== undefined && ev.detections.length > 0) {
    return ev.detections.map((d) => ({
      class_name: d.class_name,
      confidence: d.confidence,
      bbox: d.bbox,
      severity: d.severity,
    }));
  }
  return ev.defects.map((d) => ({
    class_name: d.defect_class,
    confidence: d.confidence,
    bbox: d.bbox,
    severity: d.severity,
  }));
}

export function LivePage(): JSX.Element {
  const { canManage } = useAuth();
  const [mode, setMode] = useState<Mode>('simulated');

  // shared state
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [productTypes, setProductTypes] = useState<ProductType[]>([]);
  const [productType, setProductType] = useState('flange-m8');
  const [lineCode, setLineCode] = useState('line01');

  // simulated / webcam state
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [lastResult, setLastResult] = useState<InspectionEvent | null>(null);
  const [detections, setDetections] = useState<OverlayDetection[]>([]);
  const [sessionLog, setSessionLog] = useState<InspectionEvent[]>([]);
  const [stats, setStats] = useState({ inspected: 0, passed: 0, failed: 0, fps: 0 });
  const [lastInferenceMs, setLastInferenceMs] = useState<number | null>(null);
  const [lastProcessingMs, setLastProcessingMs] = useState<number | null>(null);
  const [groundTruth, setGroundTruth] = useState<string | null>(null);
  const [frameDims, setFrameDims] = useState({ w: 640, h: 480 });

  const runningRef = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const frameIdRef = useRef('');
  const productTypeRef = useRef(productType);
  const lineCodeRef = useRef(lineCode);
  const completionTimesRef = useRef<number[]>([]);
  const failuresRef = useRef(0);
  const streamRef = useRef<MediaStream | null>(null);

  // upload state
  const [imageResult, setImageResult] = useState<InspectionImageResult | null>(null);
  const [imageDims, setImageDims] = useState({ w: 0, h: 0 });
  const [uploadBusy, setUploadBusy] = useState(false);
  const [videoSummary, setVideoSummary] = useState<VideoInspectionSummary | null>(null);
  const [maxFrames, setMaxFrames] = useState(50);

  productTypeRef.current = productType;
  lineCodeRef.current = lineCode;

  useEffect(() => {
    void (async () => {
      try {
        const [types, cam] = await Promise.all([getProductTypes(), getCameraStatus()]);
        setProductTypes(types);
        if (types.length > 0) {
          const match = types.find((t) => t.code === cam.product_type_code);
          setProductType(match !== undefined ? cam.product_type_code : types[0].code);
        }
      } catch {
        /* selects will fall back to the default product type */
      }
    })();
    return () => {
      // safety: clean timers and camera on unmount
      runningRef.current = false;
      if (timerRef.current !== null) clearTimeout(timerRef.current);
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  const registerCompletion = useCallback((ev: InspectionEvent): void => {
    const now = Date.now();
    completionTimesRef.current.push(now);
    completionTimesRef.current = completionTimesRef.current.filter((t) => now - t <= 4000);
    setStats((prev) => ({
      inspected: prev.inspected + 1,
      passed: prev.passed + (ev.result === 'PASS' ? 1 : 0),
      failed: prev.failed + (ev.result === 'FAIL' ? 1 : 0),
      fps: completionTimesRef.current.length / 4,
    }));
    setLastInferenceMs(ev.inference_ms);
    setLastProcessingMs(ev.processing_duration_ms);
  }, []);

  // WebSocket live results
  useWsEvents((msg) => {
    if (msg.type === 'live.error') {
      const err = (msg.data as { error?: string } | undefined)?.error ?? 'Unknown live inspection error';
      setError(`Live inspection error: ${err}`);
      return;
    }
    if (msg.type !== 'live.inspected') return;
    const ev = msg.data as InspectionEvent;
    failuresRef.current = 0;
    setSessionLog((prev) => [ev, ...prev].slice(0, 8));
    registerCompletion(ev);
    setLastResult(ev);
    if (frameIdRef.current !== '' && ev.frame_id === frameIdRef.current) {
      setDetections(normalizeDetections(ev));
    }
  });

  const drawBlobToCanvas = useCallback(async (blob: Blob, frameId: string): Promise<void> => {
    const canvas = canvasRef.current;
    if (canvas === null) return;
    try {
      const bitmap = await createImageBitmap(blob);
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      const ctx = canvas.getContext('2d');
      if (ctx !== null) ctx.drawImage(bitmap, 0, 0);
      bitmap.close();
      setFrameDims({ w: bitmap.width, h: bitmap.height });
    } catch {
      // fallback via <img> if createImageBitmap is unavailable
      await new Promise<void>((resolve, reject) => {
        const url = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
          canvas.width = img.naturalWidth;
          canvas.height = img.naturalHeight;
          const ctx = canvas.getContext('2d');
          if (ctx !== null) ctx.drawImage(img, 0, 0);
          setFrameDims({ w: img.naturalWidth, h: img.naturalHeight });
          URL.revokeObjectURL(url);
          resolve();
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
          reject(new Error('Cannot decode camera frame'));
        };
        img.src = url;
      });
    }
    frameIdRef.current = frameId;
    setDetections([]);
  }, []);

  // ---- simulated loop (~2 fps) ----
  const simTick = useCallback(async (): Promise<void> => {
    if (!runningRef.current) return;
    try {
      const { blob, frameId, defectPlan } = await getNextFrame();
      if (!runningRef.current) return;
      failuresRef.current = 0;
      setGroundTruth(defectPlan !== '' ? defectPlan : null);
      await drawBlobToCanvas(blob, frameId);
      const ack = await inspectFrame(productTypeRef.current, lineCodeRef.current);
      // The camera may advance between GET and POST; the ack frame_id is the
      // frame that is actually being inspected — align overlay matching to it.
      frameIdRef.current = ack.frame_id;
      if (ack.defect_plan !== undefined && ack.defect_plan.length > 0) {
        setGroundTruth(ack.defect_plan.join(', '));
      } else if (defectPlan !== '') {
        setGroundTruth(defectPlan);
      }
      // Result arrives asynchronously via WebSocket live.inspected.
    } catch (err) {
      failuresRef.current += 1;
      if (failuresRef.current >= MAX_CONSECUTIVE_FAILURES) {
        setError(
          err instanceof ApiError
            ? `Live loop stopped: ${err.message}`
            : 'Live loop stopped: repeated camera failures.',
        );
        runningRef.current = false;
        setRunning(false);
        return;
      }
    }
    if (runningRef.current) {
      timerRef.current = setTimeout(() => void simTick(), SIM_INTERVAL_MS);
    }
  }, [drawBlobToCanvas]);

  // ---- webcam loop ----
  const webcamTick = useCallback(async (): Promise<void> => {
    if (!runningRef.current) return;
    const canvas = canvasRef.current;
    const video = videoRef.current;
    if (canvas === null || video === null || video.readyState < 2) return;
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    if (ctx === null) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    setFrameDims({ w: canvas.width, h: canvas.height });
    frameIdRef.current = '';
    setDetections([]);
    try {
      const blob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob(
          (b) => (b !== null ? resolve(b) : reject(new Error('Canvas encode failed'))),
          'image/jpeg',
          0.9,
        );
      });
      const result = await inspectImage(blob, 'webcam-snapshot.jpg', {
        productTypeCode: productTypeRef.current,
        lineCode: lineCodeRef.current,
      });
      const ev: InspectionEvent = {
        ...result.inspection,
        reasons: result.decision.reasons,
        failed_rules: result.decision.failed_rules,
        measurements: result.inspection.metadata_json?.measurements,
      };
      setSessionLog((prev) => [ev, ...prev].slice(0, 8));
      registerCompletion(ev);
      setLastResult(ev);
      setDetections(normalizeDetections(ev));
      setGroundTruth(null);
    } catch (err) {
      setError(
        err instanceof ApiError ? `Webcam inspection failed: ${err.message}` : 'Webcam inspection failed.',
      );
    }
    if (runningRef.current) {
      timerRef.current = setTimeout(() => void webcamTick(), WEBCAM_INTERVAL_MS);
    }
  }, [registerCompletion]);

  const stopEverything = useCallback((): void => {
    runningRef.current = false;
    setRunning(false);
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current !== null) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, []);

  const startSimulated = useCallback((): void => {
    setError(null);
    runningRef.current = true;
    failuresRef.current = 0;
    completionTimesRef.current = [];
    setRunning(true);
    void simTick();
  }, [simTick]);

  const startWebcam = useCallback(async (): Promise<void> => {
    setError(null);
    setUploadBusy(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480, facingMode: 'environment' },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current !== null) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => undefined);
      }
      runningRef.current = true;
      completionTimesRef.current = [];
      setRunning(true);
      timerRef.current = setTimeout(() => void webcamTick(), 600);
    } catch (err) {
      setError(
        err instanceof DOMException && (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError')
          ? 'Camera permission denied. Allow camera access in your browser and try again.'
          : err instanceof DOMException && err.name === 'NotFoundError'
            ? 'No webcam found on this device.'
            : 'Could not start the webcam. It may be in use by another application.',
      );
    } finally {
      setUploadBusy(false);
    }
  }, [webcamTick]);

  const handleModeChange = (next: Mode): void => {
    stopEverything();
    setMode(next);
    setLastResult(null);
    setDetections([]);
    setGroundTruth(null);
    setError(null);
    setSessionLog([]);
    setStats({ inspected: 0, passed: 0, failed: 0, fps: 0 });
    setLastInferenceMs(null);
    setLastProcessingMs(null);
    if (next === 'image') setImageResult(null);
    if (next === 'video') setVideoSummary(null);
  };

  // ---- upload handlers ----
  const handleImageFile = async (file: File): Promise<void> => {
    setError(null);
    setImageResult(null);
    setUploadBusy(true);
    try {
      const result = await inspectImage(file, file.name, {
        productTypeCode: productTypeRef.current,
        lineCode: lineCodeRef.current,
      });
      setImageResult(result);
      setLastResult(result.inspection);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Image inspection failed.');
    } finally {
      setUploadBusy(false);
    }
  };

  const handleVideoFile = async (file: File): Promise<void> => {
    setError(null);
    setVideoSummary(null);
    setUploadBusy(true);
    try {
      const summary = await inspectVideo(file, file.name, maxFrames);
      setVideoSummary(summary);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Video inspection failed.');
    } finally {
      setUploadBusy(false);
    }
  };

  const controlsDisabled = !canManage();

  const modeTabs: Array<{ id: Mode; label: string; icon: LucideIcon }> = [
    { id: 'simulated', label: 'Simulated line', icon: ScanLine },
    { id: 'image', label: 'Upload image', icon: ImageIcon },
    { id: 'video', label: 'Upload video', icon: Film },
    { id: 'webcam', label: 'Webcam', icon: Camera },
  ];

  return (
    <PageContainer>
      {!canManage() && (
        <div className="bg-warn/10 border border-warn/40 text-warn text-xs rounded px-3 py-2 flex items-center gap-2">
          <TriangleAlert size={14} className="shrink-0" aria-hidden />
          Read-only session: triggering inspections requires the operator role. Preview is available; Start controls are disabled.
        </div>
      )}

      {/* Source selector + controls */}
      <Panel title="Inspection source" bodyClassName="p-4">
        <div className="flex flex-col lg:flex-row lg:items-end gap-4">
          <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Inspection source">
            {modeTabs.map((tab) => {
              const Icon = tab.icon;
              const active = mode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => handleModeChange(tab.id)}
                  className={`flex items-center gap-2 px-3 py-2 rounded-md border text-xs font-medium transition-colors ${
                    active
                      ? 'bg-accent/10 border-accent/50 text-accent'
                      : 'bg-edge/30 border-edge text-dim hover:text-ink hover:border-mute'
                  }`}
                >
                  <Icon size={14} aria-hidden />
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-end gap-3 lg:ml-auto">
            {mode === 'video' ? (
              <label className="flex flex-col gap-1">
                <span className="text-[10px] uppercase tracking-wider text-mute">Max frames</span>
                <select
                  value={maxFrames}
                  onChange={(e) => setMaxFrames(Number(e.target.value))}
                  className="bg-navy border border-edge rounded px-2.5 py-1.5 text-xs text-ink focus:outline-none focus:border-accent"
                >
                  {[20, 50, 100, 200].map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
              </label>
            ) : (
              <>
                <label className="flex flex-col gap-1">
                  <span className="text-[10px] uppercase tracking-wider text-mute">Product type</span>
                  <select
                    value={productType}
                    onChange={(e) => setProductType(e.target.value)}
                    disabled={running}
                    className="bg-navy border border-edge rounded px-2.5 py-1.5 text-xs text-ink focus:outline-none focus:border-accent disabled:opacity-50"
                  >
                    {productTypes.map((t) => (
                      <option key={t.code} value={t.code}>
                        {t.code}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[10px] uppercase tracking-wider text-mute">Line</span>
                  <select
                    value={lineCode}
                    onChange={(e) => setLineCode(e.target.value)}
                    disabled={running}
                    className="bg-navy border border-edge rounded px-2.5 py-1.5 text-xs text-ink focus:outline-none focus:border-accent disabled:opacity-50"
                  >
                    <option value="line01">line01</option>
                    <option value="line02">line02</option>
                  </select>
                </label>
              </>
            )}

            {(mode === 'simulated' || mode === 'webcam') && (
              <div className="flex items-center gap-2 pb-0.5">
                {mode === 'simulated' ? (
                  running ? (
                    <button
                      type="button"
                      onClick={stopEverything}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-fail/15 border border-fail/50 text-fail text-xs font-semibold hover:bg-fail/25 transition-colors"
                    >
                      <CircleStop size={14} aria-hidden /> Stop
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={startSimulated}
                      disabled={controlsDisabled}
                      title={controlsDisabled ? 'Requires operator role' : undefined}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-pass/15 border border-pass/50 text-pass text-xs font-semibold hover:bg-pass/25 transition-colors disabled:opacity-40 disabled:pointer-events-none"
                    >
                      <Play size={14} aria-hidden /> Start
                    </button>
                  )
                ) : running ? (
                  <button
                    type="button"
                    onClick={stopEverything}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-fail/15 border border-fail/50 text-fail text-xs font-semibold hover:bg-fail/25 transition-colors"
                  >
                    <CircleStop size={14} aria-hidden /> Stop
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => void startWebcam()}
                    disabled={controlsDisabled || uploadBusy}
                    title={controlsDisabled ? 'Requires operator role' : undefined}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-pass/15 border border-pass/50 text-pass text-xs font-semibold hover:bg-pass/25 transition-colors disabled:opacity-40 disabled:pointer-events-none"
                  >
                    {uploadBusy ? <Spinner size={13} className="text-pass" /> : <Camera size={14} aria-hidden />}
                    Start webcam
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </Panel>

      {error !== null && (
        <div
          role="alert"
          className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2 flex items-start gap-2"
        >
          <TriangleAlert size={14} className="mt-0.5 shrink-0" aria-hidden />
          <span className="flex-1">{error}</span>
          <button type="button" onClick={() => setError(null)} className="text-mute hover:text-ink" aria-label="Dismiss error">
            ✕
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        {/* Live feed / upload views */}
        <div className="xl:col-span-2 space-y-5 min-w-0">
          {(mode === 'simulated' || mode === 'webcam') && (
            <Panel
              title={
                <span className="flex items-center gap-2">
                  <Monitor size={12} aria-hidden />
                  {mode === 'simulated' ? 'Simulated conveyor camera' : 'Webcam feed'}
                  {running && <Badge variant="info">live</Badge>}
                </span>
              }
              actions={
                <span className="text-[11px] font-mono text-mute tabular">
                  {frameDims.w}×{frameDims.h}
                </span>
              }
              bodyClassName="p-4"
            >
              <div className="relative bg-black rounded-md overflow-hidden" style={{ aspectRatio: '4 / 3' }}>
                <video ref={videoRef} className="hidden" muted playsInline aria-hidden />
                <canvas
                  ref={canvasRef}
                  width={frameDims.w}
                  height={frameDims.h}
                  className="w-full h-full object-contain"
                  aria-label="Live inspection camera canvas"
                />
                {running && <div className="scanline" />}
                <BBoxOverlay detections={detections} frameWidth={frameDims.w} frameHeight={frameDims.h} />
                {mode === 'simulated' && !running && detections.length === 0 && lastResult === null && (
                  <div className="absolute inset-0 flex items-center justify-center">
                    <EmptyState
                      icon={ScanLine}
                      title="Feed idle"
                      message="Press Start to stream the simulated conveyor and inspect frames at ~2 fps."
                    />
                  </div>
                )}
                {mode === 'webcam' && !running && (
                  <div className="absolute inset-0 flex items-center justify-center">
                    <EmptyState
                      icon={Camera}
                      title="Webcam idle"
                      message="Start the webcam to capture and inspect snapshots every 800 ms."
                    />
                  </div>
                )}
              </div>

              {groundTruth !== null && (
                <div className="mt-2 text-[11px] font-mono text-mute">
                  ground truth: <span className="text-warn">{groundTruth}</span>
                </div>
              )}

              {lastResult !== null && (
                <div className="mt-3">
                  <ResultBanner result={lastResult.result} reasons={lastResult.reasons ?? undefined} />
                </div>
              )}

              {detections.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {detections.map((d, i) => (
                    <span key={i} className="inline-flex items-center gap-1.5 bg-edge/40 border border-edge rounded px-2 py-1 text-[11px]">
                      <SeverityChip severity={d.severity} />
                      <span className="font-mono text-ink">{d.class_name}</span>
                      <span className="font-mono text-dim">{fmtConfidence(d.confidence)}</span>
                    </span>
                  ))}
                </div>
              )}
            </Panel>
          )}

          {mode === 'image' && (
            <Panel
              title={<span className="flex items-center gap-2"><ImageIcon size={12} aria-hidden /> Image inspection</span>}
              bodyClassName="p-4"
            >
              <FileDropZone
                accept="image/*"
                icon={ImageIcon}
                label="Drop an image here or click to browse"
                hint="JPEG / PNG — inspected with the active engine"
                busy={uploadBusy}
                onFile={(f) => void handleImageFile(f)}
              />

              {imageResult !== null && (
                <div className="mt-4 space-y-4">
                  <div className="relative bg-black rounded-md overflow-hidden mx-auto" style={{ maxHeight: 420 }}>
                    <img
                      src={`/media/${imageResult.inspection.image_path}`}
                      alt={`Inspection ${shortId(imageResult.inspection.inspection_uid)}`}
                      className="max-h-[420px] w-auto mx-auto"
                      onLoad={(e) => {
                        const img = e.currentTarget;
                        setImageDims({ w: img.naturalWidth, h: img.naturalHeight });
                      }}
                    />
                    {imageDims.w > 0 && (
                      <BBoxOverlay
                        detections={normalizeDetections(imageResult.inspection)}
                        frameWidth={imageDims.w}
                        frameHeight={imageDims.h}
                      />
                    )}
                  </div>
                  <ResultBanner
                    result={imageResult.inspection.result}
                    reasons={imageResult.decision.reasons}
                  />
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <MiniStat label="Defects" value={String(imageResult.inspection.defect_count)} />
                    <MiniStat label="Inference" value={fmtMs(imageResult.inspection.inference_ms)} />
                    <MiniStat label="Pipeline" value={fmtMs(imageResult.inspection.processing_duration_ms)} />
                    <MiniStat label="Engine" value={imageResult.inspection.is_demo ? 'Demo CV' : imageResult.inspection.engine} />
                  </div>
                  {imageResult.inspection.metadata_json?.measurements !== undefined && (
                    <MeasurementsRow m={imageResult.inspection.metadata_json.measurements} />
                  )}
                </div>
              )}
            </Panel>
          )}

          {mode === 'video' && (
            <Panel
              title={<span className="flex items-center gap-2"><Film size={12} aria-hidden /> Video inspection</span>}
              bodyClassName="p-4"
            >
              <FileDropZone
                accept="video/*"
                icon={VideoIcon}
                label="Drop a video here or click to browse"
                hint={`Sampled up to ${maxFrames} frames, each inspected by the active engine`}
                busy={uploadBusy}
                onFile={(f) => void handleVideoFile(f)}
              />

              {videoSummary !== null && (
                <div className="mt-4 space-y-4">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <StatCard label="Frames in video" value={String(videoSummary.total_frames_in_video)} accent="neutral" />
                    <StatCard label="Inspected" value={String(videoSummary.inspected)} accent="accent" />
                    <StatCard label="Passed" value={String(videoSummary.passed)} accent="pass" />
                    <StatCard label="Failed" value={String(videoSummary.failed)} accent="fail" />
                  </div>
                  <div className="max-h-96 overflow-y-auto border border-edge rounded">
                    <table className="w-full text-sm">
                      <thead className="sticky top-0">
                        <tr className="bg-panel border-b border-edge">
                          <th className="text-left text-[10px] uppercase tracking-wider text-mute px-3 py-2">Frame</th>
                          <th className="text-left text-[10px] uppercase tracking-wider text-mute px-3 py-2">Result</th>
                          <th className="text-left text-[10px] uppercase tracking-wider text-mute px-3 py-2">Product</th>
                          <th className="text-left text-[10px] uppercase tracking-wider text-mute px-3 py-2">Defects</th>
                          <th className="text-left text-[10px] uppercase tracking-wider text-mute px-3 py-2">Inference</th>
                          <th className="text-left text-[10px] uppercase tracking-wider text-mute px-3 py-2">Engine</th>
                        </tr>
                      </thead>
                      <tbody>
                        {videoSummary.inspections.map((ev, i) => (
                          <tr key={ev.inspection_uid ?? i} className="border-b border-edge/60 last:border-b-0">
                            <td className="px-3 py-2 font-mono text-xs text-dim tabular">#{i + 1}</td>
                            <td className="px-3 py-2"><ResultBadge result={ev.result} /></td>
                            <td className="px-3 py-2 font-mono text-xs">{ev.product_type_code}</td>
                            <td className={`px-3 py-2 tabular text-xs ${ev.defect_count > 0 ? 'text-fail font-semibold' : 'text-dim'}`}>{ev.defect_count}</td>
                            <td className="px-3 py-2 font-mono text-xs text-dim">{fmtMs(ev.inference_ms)}</td>
                            <td className="px-3 py-2"><EngineBadge engine={ev.engine} isDemo={ev.is_demo} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </Panel>
          )}
        </div>

        {/* Right column: stats + session log */}
        <div className="space-y-5 min-w-0">
          <Panel title="Session metrics" bodyClassName="p-4">
            <div className="grid grid-cols-2 gap-3">
              <StatCard label="FPS" value={stats.fps > 0 ? stats.fps.toFixed(1) : '0.0'} icon={Zap} accent="accent" />
              <StatCard label="Inspected" value={String(stats.inspected)} icon={Cpu} accent="neutral" />
              <StatCard label="Passed" value={String(stats.passed)} accent="pass" />
              <StatCard label="Failed" value={String(stats.failed)} accent="fail" />
            </div>
            <div className="mt-3 grid grid-cols-2 gap-3">
              <div className="border border-edge rounded p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-mute mb-1">Last inference</div>
                <div className="font-mono text-sm tabular text-ink">{fmtMs(lastInferenceMs)}</div>
              </div>
              <div className="border border-edge rounded p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-mute mb-1">Last pipeline</div>
                <div className="font-mono text-sm tabular text-ink">{fmtMs(lastProcessingMs)}</div>
              </div>
            </div>
            <div className="mt-3 text-[10px] text-mute flex items-center gap-1.5">
              <Timer size={11} aria-hidden />
              FPS measured over completed inspections in the last 4 s.
            </div>
          </Panel>

          <Panel title="Session log" bodyClassName="p-0">
            {sessionLog.length === 0 ? (
              <EmptyState icon={Cpu} title="No results yet" message="Inspection results will appear here as they stream in." />
            ) : (
              <ul className="divide-y divide-edge/60 max-h-96 overflow-y-auto">
                {sessionLog.map((ev) => (
                  <li key={ev.inspection_uid} className="flex items-center gap-2 px-3 py-2 text-xs">
                    <span className="font-mono text-mute tabular w-16 shrink-0">{fmtTime(ev.inspected_at)}</span>
                    <ResultBadge result={ev.result} />
                    <span className="font-mono text-dim truncate flex-1">{ev.product_type_code}</span>
                    <span className={`tabular ${ev.defect_count > 0 ? 'text-fail' : 'text-dim'}`}>{ev.defect_count}d</span>
                    <span className="font-mono text-mute tabular w-16 text-right shrink-0">{fmtMs(ev.inference_ms)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </PageContainer>
  );
}

/* ---- small local helpers ---- */

function MiniStat({ label, value }: { label: string; value: string }): JSX.Element {
  return (
    <div className="border border-edge rounded p-2.5">
      <div className="text-[10px] uppercase tracking-wider text-mute mb-1">{label}</div>
      <div className="font-mono text-sm tabular text-ink truncate">{value}</div>
    </div>
  );
}

function MeasurementsRow({ m }: { m: Measurements }): JSX.Element {
  return (
    <div className="flex flex-wrap items-center gap-3 border border-edge rounded p-3 text-xs">
      <span className="text-[10px] uppercase tracking-wider text-mute">Measurements</span>
      {m.width_mm !== undefined && (
        <span className="font-mono text-ink">
          W <span className="text-dim">{m.width_mm.toFixed(2)} mm</span>
        </span>
      )}
      {m.height_mm !== undefined && (
        <span className="font-mono text-ink">
          H <span className="text-dim">{m.height_mm.toFixed(2)} mm</span>
        </span>
      )}
      {m.within_tolerance !== undefined && (
        <Badge variant={m.within_tolerance ? 'pass' : 'fail'}>
          {m.within_tolerance ? 'within tolerance' : 'out of tolerance'}
        </Badge>
      )}
    </div>
  );
}

interface FileDropZoneProps {
  accept: string;
  icon: LucideIcon;
  label: string;
  hint: string;
  busy: boolean;
  onFile: (file: File) => void;
}

function FileDropZone({ accept, icon: Icon, label, hint, busy, onFile }: FileDropZoneProps): JSX.Element {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const pick = (files: FileList | null): void => {
    if (files !== null && files.length > 0) onFile(files[0]);
  };

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={label}
      onClick={() => inputRef.current?.click()}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click();
      }}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        pick(e.dataTransfer.files);
      }}
      className={`border border-dashed rounded-md px-4 py-8 flex flex-col items-center gap-2 text-center cursor-pointer transition-colors ${
        dragOver ? 'border-accent bg-accent/5' : 'border-mute/50 hover:border-mute bg-edge/20'
      }`}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => pick(e.target.files)}
      />
      {busy ? (
        <Spinner size={22} />
      ) : (
        <Upload size={22} className="text-mute" strokeWidth={1.5} aria-hidden />
      )}
      <div className="text-sm text-dim">{busy ? 'Uploading and inspecting…' : label}</div>
      <div className="text-[11px] text-mute flex items-center gap-1.5">
        <Icon size={11} aria-hidden />
        {hint}
      </div>
    </div>
  );
}
