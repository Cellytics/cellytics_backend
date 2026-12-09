'use client';

import { Overview } from '@/components/Overview';
import { Page } from '@/components/Page';
import { useAuth } from '@/context/AuthContext';
import { useActiveZone } from '@/lib/useActiveZone';

export default function ZoneDashboardPage() {
  const { user } = useAuth();
  const { zoneId, zones } = useActiveZone();
  const zoneName = zones.find((z) => z.id === zoneId)?.name ?? user?.zone_name ?? 'Zone';

  return (
    <Page eyebrow={`Welcome, ${user?.name ?? ''}`} title={zoneName} subtitle="Every fellowship's cell reports, as submitted.">
      {zoneId ? (
        <Overview
          scope="zone"
          id={zoneId}
          hrefFor={(row) => `/dashboard/fellowship/${row.id}`}
          reviewHref="/dashboard/reports"
        />
      ) : (
        <p className="text-sm text-slate-500">Choose a zone in the sidebar.</p>
      )}
    </Page>
  );
}
