import '@testing-library/jest-dom/vitest';

// jsdom lacks the canvas API - provide a stub so BBoxOverlay-dependent
// components can render in tests that touch it.
if (typeof HTMLCanvasElement !== 'undefined') {
  HTMLCanvasElement.prototype.getContext = function () {
    return {
      clearRect: () => undefined,
      drawImage: () => undefined,
      fillRect: () => undefined,
      strokeRect: () => undefined,
      beginPath: () => undefined,
      moveTo: () => undefined,
      lineTo: () => undefined,
      stroke: () => undefined,
      fillText: () => undefined,
      measureText: () => ({ width: 0 }),
      save: () => undefined,
      restore: () => undefined,
    } as unknown as CanvasRenderingContext2D;
  } as unknown as typeof HTMLCanvasElement.prototype.getContext;
}
