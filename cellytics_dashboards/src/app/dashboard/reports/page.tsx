'use client';

import { Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { Page } from '@/components/Page';
import { ReportsList, type ReportsScope } from '@/components/ReportsList';
import { useActiveZone } from '@/lib/useActiveZone';

/**
 * Reports in the user's scope (the API limits what each role can see),
 * optionally narrowed with ?fellowship_id= or ?senior_cell_id=.
 */
function Reports() {
  const search = useSearchParams();
  const { zoneId, canSwitch } = useActiveZone();

  const scope: ReportsScope = {};
  const fellowship = search.get('fellowship_id');
  const seniorCell = search.get('senior_cell_id');
  if (seniorCell) scope.senior_cell_id = seniorCell;
  else if (fellowship) scope.fellowship_id = fellowship;
  else if (canSwitch && zoneId) scope.zone_id = zoneId;

  return <ReportsList scope={scope} />;
}

export default function ReportsPage() {
  return (
    <Page title="Reports" subtitle="Open a report to see its photos, approve it, or send it back with a remark.">
      <Suspense fallback={<LoadingSpinner />}>
        <Reports />
      </Suspense>
    </Page>
  );
}
