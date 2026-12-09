'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ReportView } from '@/components/ReportView';
import { ScreenHeader } from '@/components/leader/ScreenHeader';
import { useCached } from '@/lib/leader';
import type { ReportDetail } from '@/types/report';

export default function LeaderReportPage() {
  const params = useParams();
  const id = params?.id as string;
  const { data } = useCached<ReportDetail>(`/api/reports/${id}`);

  return (
    <div>
      <ScreenHeader
        title="Report"
        back
        action={
          data && data.edits_remaining > 0 ? (
            <Link href={`/app/report?edit=${id}`} className="text-sm font-semibold text-navy">
              {data.review_status === 'changes_requested' ? 'Correct' : `Edit (${data.edits_remaining} left)`}
            </Link>
          ) : null
        }
      />
      <div className="px-4">
        <ReportView reportId={id} />
      </div>
    </div>
  );
}
