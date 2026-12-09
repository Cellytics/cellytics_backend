const TONES = {
  error: 'border-red-200 bg-red-50 text-red-800',
  success: 'border-green-200 bg-green-50 text-green-800',
};

export function Alert({ tone, message, onClose }: { tone: keyof typeof TONES; message: string; onClose?: () => void }) {
  return (
    <div role={tone === 'error' ? 'alert' : 'status'}
      className={`mb-4 flex items-start justify-between gap-4 rounded-md border px-4 py-3 text-sm ${TONES[tone]}`}>
      <p className="min-w-0 break-words">{message}</p>
      {onClose && (
        <button type="button" onClick={onClose} aria-label="Dismiss" className="-m-1 shrink-0 rounded p-1 opacity-70 hover:opacity-100">
          <svg viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden>
            <path d="M4 4l8 8M12 4l-8 8" />
          </svg>
        </button>
      )}
    </div>
  );
}
