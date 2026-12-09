'use client';

import { useParams, useRouter } from 'next/navigation';
import { ReportView } from '@/components/ReportView';

export default function ReportPage() {
  const params = useParams();
  const router = useRouter();

  return (
    <div className="h-screen overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl px-5 py-7 sm:px-8">
        <button onClick={() => router.back()} className="mb-4 text-sm text-slate-500 hover:text-navy">
          ← Back
        </button>
        <ReportView reportId={params?.id as string} />
      </div>
    </div>
  );
}
