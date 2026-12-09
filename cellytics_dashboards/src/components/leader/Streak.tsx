'use client';

/**
 * Weeks in a row with a report sent. The number counts up and the week marks
 * fill in one after another, once, when the card first appears.
 */

import { useEffect, useState } from 'react';

const SHOWN = 8;

export function Streak({ weeks }: { weeks: number }) {
  const [shown, setShown] = useState(0);
  const [filled, setFilled] = useState(false);

  useEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce || weeks === 0) {
      setShown(weeks);
      setFilled(true);
      return;
    }
    const start = performance.now();
    const duration = Math.min(900, 250 + weeks * 60);
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      setShown(Math.round(weeks * (1 - Math.pow(1 - t, 3))));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    const timer = setTimeout(() => setFilled(true), 120);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
    };
  }, [weeks]);

  const lit = Math.min(weeks, SHOWN);
  const message =
    weeks === 0
      ? 'Send this week’s report to start a streak.'
      : weeks === 1
        ? 'One week sent. Keep it going.'
        : weeks < 4
          ? 'A good start. Keep it going.'
          : weeks < 12
            ? 'Faithful, week after week.'
            : 'A long, steady record.';

  return (
    <section className="rounded-2xl bg-navy px-5 py-4 text-white" aria-label={`${weeks} week streak`}>
      <div className="flex items-end justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.14em] text-white/60">Streak</p>
          <p className="mt-1 font-serif text-4xl leading-none tabular-nums">
            {shown}
            <span className="ml-1.5 font-sans text-sm font-normal text-white/70">
              week{weeks === 1 ? '' : 's'} in a row
            </span>
          </p>
        </div>
        <div className="flex items-end gap-1" aria-hidden>
          {Array.from({ length: SHOWN }, (_, i) => {
            const on = i >= SHOWN - lit;
            const order = i - (SHOWN - lit);
            return (
              <span
                key={i}
                className="w-2 rounded-full bg-white/15"
                style={{ height: 10 + i * 3 }}
              >
                <span
                  className="block h-full w-full origin-bottom rounded-full bg-gold"
                  style={{
                    transform: `scaleY(${on && filled ? 1 : 0})`,
                    transition: 'transform 420ms cubic-bezier(.2,.8,.2,1)',
                    transitionDelay: `${Math.max(0, order) * 70}ms`,
                  }}
                />
              </span>
            );
          })}
        </div>
      </div>
      <p className="mt-3 text-sm text-white/75">{message}</p>
    </section>
  );
}
