/**
 * Singleton WebSocket manager with auto-reconnect (exponential backoff, max 5s).
 * Builds the URL from window.location (wss on https) + token query param, and
 * fans out incoming events to subscribers. Multiple hooks share one connection.
 */
import { useEffect, useRef, useState } from 'react';
import { readStoredAuth } from './client';
import type { WsEnvelope, WsEventListener, WsStatus, WsStatusListener } from './wsTypes';

const PING_INTERVAL_MS = 25000;

class WebSocketManager {
  private ws: WebSocket | null = null;
  private eventListeners = new Set<WsEventListener>();
  private statusListeners = new Set<WsStatusListener>();
  private statusValue: WsStatus = 'disconnected';
  private attempt = 0;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private manualClose = false;

  private setStatus(s: WsStatus): void {
    if (this.statusValue === s) return;
    this.statusValue = s;
    for (const l of this.statusListeners) l(s);
  }

  private clearTimers(): void {
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.pingTimer !== null) {
      clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.manualClose) return;
    const delay = Math.min(1000 * 2 ** this.attempt, 5000);
    this.attempt += 1;
    this.clearTimers();
    this.reconnectTimer = setTimeout(() => this.connect(), delay);
  }

  private connect(): void {
    const auth = readStoredAuth();
    if (!auth) {
      this.setStatus('disconnected');
      return;
    }
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const url = `${proto}://${window.location.host}/api/ws?token=${encodeURIComponent(auth.token)}`;
    this.setStatus('connecting');
    let ws: WebSocket;
    try {
      ws = new WebSocket(url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.ws = ws;

    ws.onopen = () => {
      this.attempt = 0;
      this.setStatus('connected');
      if (this.pingTimer === null) {
        this.pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send('ping');
        }, PING_INTERVAL_MS);
      }
    };

    ws.onmessage = (ev: MessageEvent) => {
      let msg: WsEnvelope;
      try {
        msg = JSON.parse(String(ev.data)) as WsEnvelope;
      } catch {
        return;
      }
      if (msg.type === 'pong') return;
      for (const l of this.eventListeners) l(msg);
    };

    ws.onerror = () => {
      try {
        ws.close();
      } catch {
        /* noop */
      }
    };

    ws.onclose = () => {
      if (this.pingTimer !== null) {
        clearInterval(this.pingTimer);
        this.pingTimer = null;
      }
      if (this.ws === ws) this.ws = null;
      this.setStatus('disconnected');
      if (!this.manualClose) this.scheduleReconnect();
    };
  }

  /** Idempotent start of the connection (safe to call from many components). */
  start(): void {
    if (
      this.ws &&
      (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }
    this.manualClose = false;
    this.connect();
  }

  stop(): void {
    this.manualClose = true;
    this.clearTimers();
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        /* noop */
      }
      this.ws = null;
    }
    this.setStatus('disconnected');
    this.attempt = 0;
  }

  /** Kick an immediate reconnect (used after token changes / drops). */
  reconnect(): void {
    this.manualClose = true;
    this.clearTimers();
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        /* noop */
      }
      this.ws = null;
    }
    this.manualClose = false;
    this.attempt = 0;
    this.connect();
  }

  subscribe(listener: WsEventListener): () => void {
    this.eventListeners.add(listener);
    return () => {
      this.eventListeners.delete(listener);
    };
  }

  onStatus(listener: WsStatusListener): () => void {
    this.statusListeners.add(listener);
    return () => {
      this.statusListeners.delete(listener);
    };
  }

  getStatus(): WsStatus {
    return this.statusValue;
  }

  send(text: string): boolean {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(text);
      return true;
    }
    return false;
  }
}

export const wsManager = new WebSocketManager();

/** Subscribe to incoming WS events with a stable handler (no resubscribe churn). */
export function useWsEvents(handler: WsEventListener): void {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    return wsManager.subscribe((msg) => ref.current(msg));
  }, []);
}

/** Observe connection status for badges/dots. */
export function useWsStatus(): WsStatus {
  const [status, setStatus] = useState<WsStatus>(wsManager.getStatus());
  useEffect(() => {
    return wsManager.onStatus(setStatus);
  }, []);
  return status;
}
