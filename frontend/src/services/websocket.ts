import type { WebSocketAlert } from '@/models/types';

type MessageHandler = (msg: WebSocketAlert) => void;
type StatusHandler = (status: 'connected' | 'disconnected' | 'error') => void;

class WebSocketClient {
  private ws: WebSocket | null = null;
  private url: string;
  private reconnectInterval: number;
  private maxReconnectAttempts: number;
  private reconnectAttempts = 0;
  private messageHandlers: MessageHandler[] = [];
  private statusHandlers: StatusHandler[] = [];
  private shouldReconnect = true;

  constructor(
    url: string = `ws://${window.location.host}/api/v1/ws/alerts`,
    reconnectInterval = 3000,
    maxReconnectAttempts = 10
  ) {
    this.url = url;
    this.reconnectInterval = reconnectInterval;
    this.maxReconnectAttempts = maxReconnectAttempts;
  }

  connect() {
    if (this.ws?.readyState === WebSocket.OPEN) return;

    this.shouldReconnect = true;
    this.ws = new WebSocket(this.url);

    this.ws.onopen = () => {
      this.reconnectAttempts = 0;
      this._notifyStatus('connected');
      console.log('[WS] Connected');
    };

    this.ws.onmessage = (event) => {
      try {
        const msg: WebSocketAlert = JSON.parse(event.data);
        this.messageHandlers.forEach((h) => h(msg));
      } catch (e) {
        console.error('[WS] Parse error:', e);
      }
    };

    this.ws.onclose = () => {
      this._notifyStatus('disconnected');
      if (this.shouldReconnect) {
        this._scheduleReconnect();
      }
    };

    this.ws.onerror = (error) => {
      this._notifyStatus('error');
      console.error('[WS] Error:', error);
    };
  }

  disconnect() {
    this.shouldReconnect = false;
    this.ws?.close();
    this.ws = null;
  }

  onMessage(handler: MessageHandler) {
    this.messageHandlers.push(handler);
    return () => {
      this.messageHandlers = this.messageHandlers.filter((h) => h !== handler);
    };
  }

  onStatus(handler: StatusHandler) {
    this.statusHandlers.push(handler);
    return () => {
      this.statusHandlers = this.statusHandlers.filter((h) => h !== handler);
    };
  }

  private _notifyStatus(status: 'connected' | 'disconnected' | 'error') {
    this.statusHandlers.forEach((h) => h(status));
  }

  private _scheduleReconnect() {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.error('[WS] Max reconnect attempts reached');
      return;
    }
    this.reconnectAttempts++;
    setTimeout(() => {
      console.log(`[WS] Reconnecting... attempt ${this.reconnectAttempts}`);
      this.connect();
    }, this.reconnectInterval);
  }
}

export const wsClient = new WebSocketClient();
