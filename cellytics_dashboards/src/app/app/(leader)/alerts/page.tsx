'use client';

import Link from 'next/link';
import { useEffect } from 'react';
import { ScreenHeader } from '@/components/leader/ScreenHeader';
import { apiClient } from '@/lib/api';
import { useCached, type NotificationList } from '@/lib/leader';

const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';

export default function AlertsPage() {
  const { data, error } = useCached<NotificationList>('/api/notifications', { limit: 50 });

  // Opening the list counts as reading it.
  useEffect(() => {
    if (data?.unread_count) apiClient.post('/api/notifications/read-all').catch(() => undefined);
  }, [data?.unread_count]);

  const items = data?.notifications ?? [];

  return (
    <div>
      <ScreenHeader title="Messages" back />
      <div className="space-y-2 px-4">
        {items.map((n) => {
          const body = (
            <>
              <div className="flex items-start gap-2">
                {!n.is_read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-gold" aria-label="New" />}
                <p className="flex-1 whitespace-pre-line text-sm text-slate-800">{n.message}</p>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {when(n.created_at)}
                {n.data?.report_id ? ' · Open report' : ''}
              </p>
            </>
          );
          return n.data?.report_id ? (
            <Link key={n.id} href={`/app/history/${n.data.report_id}`} className="block rounded-2xl bg-white px-4 py-3">
              {body}
            </Link>
          ) : (
            <div key={n.id} className="rounded-2xl bg-white px-4 py-3">
              {body}
            </div>
          );
        })}
        {data && items.length === 0 && <p className="py-16 text-center text-sm text-slate-500">No messages yet.</p>}
        {!data && error && <p className="py-16 text-center text-sm text-slate-500">{error}</p>}
      </div>
    </div>
  );
}
