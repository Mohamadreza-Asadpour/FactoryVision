/**
 * BBoxOverlay — renders detection bounding boxes on a transparent canvas
 * layered over an image/frame. Detections come in original frame coordinates
 * (e.g. 640x480) and are scaled to the rendered element size.
 */
import { useEffect, useRef } from 'react';

export interface OverlayDetection {
  class_name: string;
  confidence: number;
  bbox: number[]; // x, y, w, h in original frame coords
  severity: string;
}

export function severityColor(severity: string): string {
  switch (severity.toLowerCase()) {
    case 'critical':
      return '#F87171';
    case 'major':
      return '#FBBF24';
    default:
      return '#22D3EE';
  }
}

interface BBoxOverlayProps {
  detections: OverlayDetection[];
  frameWidth: number;
  frameHeight: number;
  className?: string;
}

export function BBoxOverlay({
  detections,
  frameWidth,
  frameHeight,
  className = '',
}: BBoxOverlayProps): JSX.Element {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const parent = canvas.parentElement;
    if (!parent) return;

    const draw = (): void => {
      const cssW = parent.clientWidth;
      const cssH = parent.clientHeight;
      if (cssW === 0 || cssH === 0) return;
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cssW, cssH);

      if (frameWidth <= 0 || frameHeight <= 0) return;
      const sx = cssW / frameWidth;
      const sy = cssH / frameHeight;

      for (const det of detections) {
        const [x, y, w, h] = det.bbox;
        if (x === undefined || y === undefined || w === undefined || h === undefined) continue;
        const px = x * sx;
        const py = y * sy;
        const pw = Math.max(w * sx, 3);
        const ph = Math.max(h * sy, 3);
        const color = severityColor(det.severity);

        ctx.strokeStyle = color;
        ctx.lineWidth = 2;
        ctx.strokeRect(px, py, pw, ph);

        // subtle corner ticks for the industrial look
        ctx.lineWidth = 3;
        const tick = Math.min(pw, ph, 14);
        ctx.beginPath();
        ctx.moveTo(px, py + tick);
        ctx.lineTo(px, py);
        ctx.lineTo(px + tick, py);
        ctx.moveTo(px + pw - tick, py + ph);
        ctx.lineTo(px + pw, py + ph);
        ctx.lineTo(px + pw, py + ph - tick);
        ctx.stroke();

        const label = `${det.class_name} ${(det.confidence * 100).toFixed(0)}%`;
        ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, monospace';
        const textW = ctx.measureText(label).width;
        const labelH = 14;
        let labelY = py - labelH - 2;
        if (labelY < 0) labelY = py + ph + 2;
        let labelX = px;
        if (labelX + textW + 8 > cssW) labelX = Math.max(cssW - textW - 8, 0);

        ctx.fillStyle = color;
        ctx.globalAlpha = 0.92;
        ctx.fillRect(labelX, labelY, textW + 8, labelH);
        ctx.globalAlpha = 1;
        ctx.fillStyle = '#0A0F1C';
        ctx.fillText(label, labelX + 4, labelY + 10.5);
      }
    };

    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(parent);
    return () => ro.disconnect();
  }, [detections, frameWidth, frameHeight]);

  return (
    <canvas
      ref={canvasRef}
      className={`absolute inset-0 w-full h-full pointer-events-none z-5 ${className}`}
      aria-hidden
    />
  );
}
