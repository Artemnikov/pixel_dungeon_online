import { getApiBaseUrl } from '../config/urls.js';

export interface ClientErrorPayload {
  source: string;
  message: string;
  stack?: string;
  component_stack?: string;
  context?: string;
}

export interface ReportClientErrorOptions {
  now?: () => number;
  fetchImpl?: typeof fetch;
  apiBaseUrl?: string;
}

const DEDUP_WINDOW_MS = 60_000;
const SESSION_MAX_REPORTS = 10;

const seenErrors = new Map<string, number>();
let sessionReportCount = 0;
let uninstallGlobalHandlers: (() => void) | null = null;

function resolveApiBaseUrl(explicit?: string): string {
  if (explicit !== undefined) {
    return explicit.replace(/\/$/, '');
  }
  try {
    return getApiBaseUrl();
  } catch {
    const runtimeUrl =
      typeof window !== 'undefined'
        ? (window as { __APP_CONFIG__?: { API_URL?: string } }).__APP_CONFIG__?.API_URL
        : undefined;
    return typeof runtimeUrl === 'string' ? runtimeUrl.trim().replace(/\/$/, '') : '';
  }
}

export function resetErrorReporterState(): void {
  seenErrors.clear();
  sessionReportCount = 0;
}

export function reportClientError(
  payload: ClientErrorPayload,
  options?: ReportClientErrorOptions,
): void {
  try {
    const message = (payload.message ?? '').trim();
    if (!message) {
      return;
    }
    if (sessionReportCount >= SESSION_MAX_REPORTS) {
      return;
    }

    const source = (payload.source ?? 'unknown').trim() || 'unknown';
    const now = options?.now ? options.now() : Date.now();
    const key = `${source}\0${message.slice(0, 120)}`;
    const lastSeen = seenErrors.get(key);
    if (lastSeen !== undefined && now - lastSeen < DEDUP_WINDOW_MS) {
      return;
    }

    const fetchFn = options?.fetchImpl ?? (typeof fetch === 'function' ? fetch : undefined);
    if (!fetchFn) {
      return;
    }

    seenErrors.set(key, now);
    sessionReportCount += 1;

    const baseUrl = resolveApiBaseUrl(options?.apiBaseUrl);
    const body = {
      source,
      message,
      stack: payload.stack,
      component_stack: payload.component_stack,
      context: payload.context,
      version: typeof __APP_VERSION__ !== 'undefined' ? __APP_VERSION__ : undefined,
      url: typeof window !== 'undefined' && window.location ? window.location.href : undefined,
      user_agent: typeof navigator !== 'undefined' ? navigator.userAgent : undefined,
    };

    const result = fetchFn(`${baseUrl}/api/client-error`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      keepalive: true,
    });
    if (result && typeof result.catch === 'function') {
      result.catch(() => {});
    }
  } catch {
    return;
  }
}

export function installGlobalErrorHandlers(options?: ReportClientErrorOptions): () => void {
  if (uninstallGlobalHandlers !== null) {
    return uninstallGlobalHandlers;
  }
  if (typeof window === 'undefined' || typeof window.addEventListener !== 'function') {
    return () => {};
  }

  const handleError = (event: ErrorEvent): void => {
    const err = event.error instanceof Error ? event.error : undefined;
    const message =
      event.message ||
      err?.message ||
      (event.error !== undefined && event.error !== null ? String(event.error) : '');
    const stack = err?.stack;
    const context = event.filename
      ? `${event.filename}:${event.lineno ?? 0}:${event.colno ?? 0}`
      : undefined;
    reportClientError(
      {
        source: 'window.error',
        message,
        stack,
        context,
      },
      options,
    );
  };

  const handleUnhandledRejection = (event: PromiseRejectionEvent): void => {
    const reason = event.reason;
    const isError = reason instanceof Error;
    const message = isError ? reason.message || String(reason) : String(reason);
    const stack = isError ? reason.stack : undefined;
    reportClientError(
      {
        source: 'unhandledrejection',
        message,
        stack,
      },
      options,
    );
  };

  window.addEventListener('error', handleError);
  window.addEventListener('unhandledrejection', handleUnhandledRejection);

  const cleanup = (): void => {
    if (uninstallGlobalHandlers !== cleanup) {
      return;
    }
    uninstallGlobalHandlers = null;
    if (typeof window !== 'undefined' && typeof window.removeEventListener === 'function') {
      window.removeEventListener('error', handleError);
      window.removeEventListener('unhandledrejection', handleUnhandledRejection);
    }
  };

  uninstallGlobalHandlers = cleanup;
  return cleanup;
}
