/**
 * Meeting photos in the browser: when was it taken, and a smaller copy that
 * can wait in the outbox and upload quickly on a weak connection.
 */

export type PhotoSource = 'camera' | 'gallery';

export interface PreparedPhoto {
  /** JPEG, already shrunk, as a data URL so it survives in the outbox. */
  dataUrl: string;
  taken_at: string | null;
  source: PhotoSource;
}

const MAX_SIDE = 1600;
const QUALITY = 0.8;
/** Phones in the zone run on West Africa Time; EXIF dates carry no zone. */
const LOCAL_OFFSET = '+01:00';

/**
 * DateTimeOriginal (or DateTime) from a JPEG's EXIF block, as ISO 8601.
 * Returns null for other formats or when the camera wrote no date.
 */
export async function readExifDate(file: Blob): Promise<string | null> {
  const view = new DataView(await file.slice(0, 128 * 1024).arrayBuffer());
  if (view.byteLength < 4 || view.getUint16(0) !== 0xffd8) return null;

  let offset = 2;
  while (offset + 4 < view.byteLength) {
    const marker = view.getUint16(offset);
    const size = view.getUint16(offset + 2);
    if (marker === 0xffe1 && view.getUint32(offset + 4) === 0x45786966) {
      return parseExif(view, offset + 10);
    }
    if ((marker & 0xff00) !== 0xff00) return null;
    offset += 2 + size;
  }
  return null;
}

function parseExif(view: DataView, tiff: number): string | null {
  const little = view.getUint16(tiff) === 0x4949;
  const u16 = (at: number) => view.getUint16(at, little);
  const u32 = (at: number) => view.getUint32(at, little);

  const readAscii = (at: number, length: number) => {
    let s = '';
    for (let i = 0; i < length && at + i < view.byteLength; i++) {
      const c = view.getUint8(at + i);
      if (c === 0) break;
      s += String.fromCharCode(c);
    }
    return s;
  };

  const findTag = (ifd: number, tag: number): number | null => {
    if (ifd + 2 > view.byteLength) return null;
    const count = u16(ifd);
    for (let i = 0; i < count; i++) {
      const entry = ifd + 2 + i * 12;
      if (entry + 12 > view.byteLength) return null;
      if (u16(entry) === tag) return entry;
    }
    return null;
  };

  const ifd0 = tiff + u32(tiff + 4);
  const exifPointer = findTag(ifd0, 0x8769);
  let raw: string | null = null;
  if (exifPointer !== null) {
    const exifIfd = tiff + u32(exifPointer + 8);
    const original = findTag(exifIfd, 0x9003);
    if (original !== null) raw = readAscii(tiff + u32(original + 8), 19);
  }
  if (!raw) {
    const plain = findTag(ifd0, 0x0132);
    if (plain !== null) raw = readAscii(tiff + u32(plain + 8), 19);
  }

  const match = raw?.match(/^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})/);
  if (!match || match[1] === '0000') return null;
  const [, y, mo, d, h, mi, s] = match;
  return `${y}-${mo}-${d}T${h}:${mi}:${s}${LOCAL_OFFSET}`;
}

/** Shrink to at most 1600px on the long side and re-encode as JPEG. */
export async function shrink(file: Blob): Promise<string> {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('This file could not be opened as a photo.'));
      el.src = url;
    });
    const scale = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(img.naturalWidth * scale);
    canvas.height = Math.round(img.naturalHeight * scale);
    canvas.getContext('2d')?.drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', QUALITY);
  } finally {
    URL.revokeObjectURL(url);
  }
}

const DAY = 86_400_000;

/**
 * Why a photo can't be used for this meeting, or null if it can.
 * Mirrors the server: the meeting week, with a day's slack either side.
 */
export function photoDateProblem(takenAt: string | null, meetingDate: string): string | null {
  if (!takenAt || !meetingDate) return null;
  const taken = new Date(takenAt).getTime();
  const { start, end } = weekOf(meetingDate);
  if (taken >= start.getTime() - DAY && taken < end.getTime() + DAY) return null;
  const fmt = (t: Date) => t.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  return (
    `This photo was taken on ${fmt(new Date(taken))}, outside the meeting week ` +
    `(${fmt(start)} – ${fmt(new Date(end.getTime() - DAY))}). Use a photo from this week's meeting.`
  );
}

/** The Monday-to-Sunday week containing a YYYY-MM-DD date (local calendar). */
export function weekOf(meetingDate: string) {
  const [y, m, d] = meetingDate.split('-').map(Number);
  const day = new Date(Date.UTC(y, m - 1, d));
  const weekday = (day.getUTCDay() + 6) % 7;
  // Midnight WAT is 23:00 UTC the evening before.
  const start = new Date(Date.UTC(y, m - 1, d - weekday) - 60 * 60 * 1000);
  return { start, end: new Date(start.getTime() + 7 * DAY) };
}

export async function preparePhoto(file: File, source: PhotoSource): Promise<PreparedPhoto> {
  const exif = await readExifDate(file).catch(() => null);
  let taken_at = exif;
  if (!taken_at) {
    // Without EXIF, a fresh camera shot is "now"; a gallery file falls back to
    // its modified time, which for a phone photo is when it was taken.
    taken_at = source === 'camera' ? new Date().toISOString() : file.lastModified ? new Date(file.lastModified).toISOString() : null;
  }
  return { dataUrl: await shrink(file), taken_at, source };
}
