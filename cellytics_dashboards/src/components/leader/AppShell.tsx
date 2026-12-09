'use client';

/**
 * The leader app frame: a phone-width column with a tab bar, and the outbox
 * kept moving (on open, when the connection returns, when the app comes back
 * to the foreground).
 */

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { HistoryIcon, HomeIcon, PeopleIcon, UserIcon } from '@/components/leader/icons';
import { onOutboxChange, readOutbox, syncOutbox, type OutboxItem } from '@/lib/outbox';

interface SyncState {
  waiting: OutboxItem[];
  online: boolean;
  syncing: boolean;
  syncNow: () => Promise<void>;
  /** Bumped after reports were sent, so screens can refetch. */
  sentVersion: number;
}

const SyncContext = createContext<SyncState | null>(null);

export function useSync() {
  const ctx = useContext(SyncContext);
  if (!ctx) throw new Error('useSync must be used inside AppShell');
  return ctx;
}

const TABS = [
  { href: '/app', label: 'Home', Icon: HomeIcon },
  { href: '/app/history', label: 'Reports', Icon: HistoryIcon },
  { href: '/app/members', label: 'Members', Icon: PeopleIcon },
  { href: '/app/profile', label: 'Profile', Icon: UserIcon },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [waiting, setWaiting] = useState<OutboxItem[]>([]);
  const [online, setOnline] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [sentVersion, setSentVersion] = useState(0);

  const syncNow = useCallback(async () => {
    if (!readOutbox().some((i) => !i.error)) return;
    setSyncing(true);
    try {
      const result = await syncOutbox();
      if (result.sent > 0) setSentVersion((v) => v + 1);
    } finally {
      setSyncing(false);
    }
  }, []);

  useEffect(() => {
    setWaiting(readOutbox());
    setOnline(navigator.onLine);
    const refresh = () => setWaiting(readOutbox());
    const goOnline = () => {
      setOnline(true);
      syncNow();
    };
    const goOffline = () => setOnline(false);
    const visible = () => document.visibilityState === 'visible' && syncNow();

    const stop = onOutboxChange(refresh);
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);
    document.addEventListener('visibilitychange', visible);
    syncNow();
    if ('serviceWorker' in navigator && process.env.NODE_ENV === 'production') {
      navigator.serviceWorker.register('/sw.js').catch(() => undefined);
    }
    return () => {
      stop();
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', goOffline);
      document.removeEventListener('visibilitychange', visible);
    };
  }, [syncNow]);

  const showTabs = !pathname.startsWith('/app/report');

  return (
    <SyncContext.Provider value={{ waiting, online, syncing, syncNow, sentVersion }}>
      <div className="min-h-[100dvh] bg-[#F6F5F1]">
        <main className={`mx-auto max-w-md ${showTabs ? 'pb-24' : 'pb-8'}`}>{children}</main>
        {showTabs && (
          <nav
            className="fixed inset-x-0 bottom-0 z-20 border-t border-gray-200 bg-white/95 backdrop-blur"
            style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
            aria-label="Main"
          >
            <ul className="mx-auto flex max-w-md">
              {TABS.map(({ href, label, Icon }) => {
                const active = href === '/app' ? pathname === '/app' : pathname.startsWith(href);
                return (
                  <li key={href} className="flex-1">
                    <Link
                      href={href}
                      aria-current={active ? 'page' : undefined}
                      className={`flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-medium ${
                        active ? 'text-navy' : 'text-slate-400'
                      }`}
                    >
                      <Icon />
                      {label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        )}
      </div>
    </SyncContext.Provider>
  );
}
