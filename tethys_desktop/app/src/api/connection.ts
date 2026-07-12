/**
 * Shared API connection utilities for Tethys Desktop.
 *
 * Centralizes runtime port resolution logic so that client.ts and websocket.ts
 * use a single source of truth.
 */

/**
 * Resolve the API port at runtime.
 * - Dev mode: Vite injects VITE_API_PORT via env var from launcher.py
 * - Static mode: launcher.py writes runtime_config.js setting window.__TETHYS_API_PORT__
 * - Fallback: default 17890
 */
export function resolveApiPort(): number {
  // 1. Vite env var (dev mode - set by launcher.py via process env)
  const envPort = (import.meta as any).env?.VITE_API_PORT;
  if (envPort) return Number(envPort);
  // 2. Runtime config injected into static build by launcher.py
  const winPort = (window as any).__TETHYS_API_PORT__;
  if (winPort) return Number(winPort);
  // 3. Default
  return 17890;
}

/** Base HTTP URL for the API (e.g. http://127.0.0.1:17890/api). */
export const API_BASE_URL = `http://127.0.0.1:${resolveApiPort()}/api`;

/** Base WebSocket URL for real-time updates. */
export const WS_BASE_URL = `ws://127.0.0.1:${resolveApiPort()}/ws/status`;
