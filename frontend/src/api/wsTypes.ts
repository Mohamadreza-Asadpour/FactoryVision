/**
 * WebSocket types shared by the WS manager and pages.
 */

export type WsStatus = 'connecting' | 'connected' | 'disconnected';

export interface WsEnvelope {
  type: string;
  data?: unknown;
}

export type WsEventListener = (msg: WsEnvelope) => void;
export type WsStatusListener = (status: WsStatus) => void;
