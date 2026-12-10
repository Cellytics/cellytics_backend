'use client';

import { useEffect, useRef, useState, type CSSProperties } from 'react';

export interface Action {
  label: string;
  run: () => void;
  danger?: boolean;
}

const MENU_WIDTH = 192;

/** A small "more" button that opens a list of actions. The list is placed
 * against the screen, so scrolling tables and cards never clip it. */
export function ActionMenu({ actions, label }: { actions: Action[]; label: string }) {
  const [open, setOpen] = useState(false);
  const [style, setStyle] = useState<CSSProperties>({});
  const ref = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  const toggle = () => {
    if (!open && button.current) {
      const r = button.current.getBoundingClientRect();
      const height = actions.length * 36 + 8;
      const below = r.bottom + 4 + height <= window.innerHeight;
      setStyle({
        position: 'fixed',
        width: MENU_WIDTH,
        left: Math.max(8, Math.min(r.right - MENU_WIDTH, window.innerWidth - MENU_WIDTH - 8)),
        ...(below ? { top: r.bottom + 4 } : { bottom: window.innerHeight - r.top + 4 }),
      });
    }
    setOpen((o) => !o);
  };

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const dismiss = () => setOpen(false);
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    window.addEventListener('scroll', dismiss, true);
    window.addEventListener('resize', dismiss);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', close);
      window.removeEventListener('scroll', dismiss, true);
      window.removeEventListener('resize', dismiss);
    };
  }, [open]);

  return (
    <div ref={ref} className="shrink-0">
      <button
        ref={button}
        type="button"
        onClick={toggle}
        aria-label={`Actions for ${label}`}
        aria-expanded={open}
        className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
      >
        <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden>
          <circle cx="4" cy="10" r="1.6" /><circle cx="10" cy="10" r="1.6" /><circle cx="16" cy="10" r="1.6" />
        </svg>
      </button>
      {open && (
        <ul role="menu" style={style} className="z-40 overflow-hidden rounded-md border border-gray-200 bg-white py-1 text-left text-sm shadow-lg">
          {actions.map((a) => (
            <li key={a.label}>
              <button
                role="menuitem"
                type="button"
                onClick={() => { setOpen(false); a.run(); }}
                className={`block w-full px-3 py-2 text-left hover:bg-slate-50 ${a.danger ? 'text-red-700' : 'text-slate-700'}`}
              >
                {a.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
