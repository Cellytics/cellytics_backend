/**
 * Reports waiting to be sent.
 *
 * Every report goes through the outbox, online or not: it is saved here
 * first, then sent. If the connection drops it simply stays until the next
 * sync (app opened, connection back, or "Send now"). Each report carries a
 * client_id, so sending it twice never creates two reports.
 */

import { apiClient, getErrorMessage, isApiError } from '@/lib/api';
import type { PreparedPhoto } from '@/lib/photos';

const KEY = 'cellytics:outbox';
const CHANGED = 'cellytics:outbox-changed';

export interface OutboxPhoto extends PreparedPhoto {
  /** Set once uploaded, so a retry doesn't upload it again. */
  url?: string;
}

export interface OutboxItem {
  client_id: string;
  /** Set when this is a correction to a report already on the server. */
  report_id?: string;
  cell_name: string;
  meeting_date: string;
  created_at: string;
  payload: Record<string, unknown>;
  photos: OutboxPhoto[];
  /** Why the server refused it; the leader has to fix or discard it. */
  error?: string;
}

export const newClientId = () =>
  (typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
  ).replace(/[^A-Za-z0-9_-]/g, '');

/**
 * Reports refused with this were stopped by an upload bug (since fixed), not
 * by anything the leader wrote. They count as waiting again, so they send.
 */
const LOST_PHOTO_ERROR = 'file: Field required';

export function readOutbox(): OutboxItem[] {
  try {
    const items: OutboxItem[] = JSON.parse(localStorage.getItem(KEY) || '[]');
    return items.map((i) => (i.error === LOST_PHOTO_ERROR ? { ...i, error: undefined } : i));
  } catch {
    return [];
  }
}

function writeOutbox(items: OutboxItem[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(items));
  } catch {
    throw new Error('This phone is out of space for saved reports. Send or discard the waiting ones first.');
  }
  window.dispatchEvent(new Event(CHANGED));
}

export function addToOutbox(item: OutboxItem) {
  writeOutbox([...readOutbox().filter((i) => i.client_id !== item.client_id), item]);
}

export function discardFromOutbox(clientId: string) {
  writeOutbox(readOutbox().filter((i) => i.client_id !== clientId));
}

function updateItem(clientId: string, patch: Partial<OutboxItem>) {
  writeOutbox(readOutbox().map((i) => (i.client_id === clientId ? { ...i, ...patch } : i)));
}

export function onOutboxChange(listener: () => void) {
  const storage = (e: StorageEvent) => e.key === KEY && listener();
  window.addEventListener(CHANGED, listener);
  window.addEventListener('storage', storage);
  return () => {
    window.removeEventListener(CHANGED, listener);
    window.removeEventListener('storage', storage);
  };
}

async function uploadPhoto(photo: OutboxPhoto): Promise<string> {
  const blob = await (await fetch(photo.dataUrl)).blob();
  const form = new FormData();
  form.append('file', blob, 'meeting-photo.jpg');
  const { data } = await apiClient.post<{ url: string }>('/api/uploads/report-photo', form, {
    timeout: 120_000,
  });
  return data.url;
}

async function sendOne(item: OutboxItem): Promise<void> {
  const photos = [...item.photos];
  for (let i = 0; i < photos.length; i++) {
    if (!photos[i].url) {
      photos[i] = { ...photos[i], url: await uploadPhoto(photos[i]) };
      updateItem(item.client_id, { photos });
    }
  }

  // __form is the leader's own copy of what they typed; the server doesn't need it.
  const { __form: _form, ...payload } = item.payload;
  const body = {
    ...payload,
    client_id: item.client_id,
    synced_from_offline: Date.now() - new Date(item.created_at).getTime() > 60_000,
    photos: photos.map((p) => ({ url: p.url, taken_at: p.taken_at, source: p.source })),
  };

  if (item.report_id) {
    await apiClient.put(`/api/reports/${item.report_id}`, body, { timeout: 60_000 });
  } else {
    // A retry of the same client_id is answered with the stored report, so
    // only a genuinely different report for the same week is refused (409).
    await apiClient.post('/api/reports/submit', body, { timeout: 60_000 });
  }
}

/**
 * Failures to try again later without bothering the leader: no connection,
 * server trouble, or a signed-out session (they sign in, then it goes).
 */
const isTemporary = (err: unknown) => {
  if (!isApiError(err) || !err.response) return true;
  const status = err.response.status;
  return status === 401 || status === 403 || status === 408 || status === 429 || status >= 500;
};

const refusalMessage = (err: unknown) => {
  if (isApiError(err) && err.response?.status === 409) {
    return 'A report for this week was already sent. Open it from History to make changes.';
  }
  return getErrorMessage(err);
};

let running: Promise<SyncResult> | null = null;

export interface SyncResult {
  sent: number;
  waiting: number;
  offline: boolean;
}

/** Send everything that can be sent. Safe to call often; runs one at a time. */
export function syncOutbox(): Promise<SyncResult> {
  if (running) return running;
  running = (async () => {
    let sent = 0;
    let offline = false;
    for (const item of readOutbox()) {
      if (item.error) continue;
      try {
        await sendOne(item);
        discardFromOutbox(item.client_id);
        sent++;
      } catch (err) {
        if (isTemporary(err)) {
          offline = !isApiError(err) || !err.response;
          break;
        }
        updateItem(item.client_id, { error: refusalMessage(err) });
      }
    }
    return { sent, waiting: readOutbox().length, offline };
  })().finally(() => {
    running = null;
  });
  return running;
}

/** Clear a refusal so the item is tried again (after the leader fixed it). */
export function retryItem(clientId: string) {
  updateItem(clientId, { error: undefined });
}
