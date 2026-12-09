'use client';

import { useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { LoadingSpinner } from '@/components/LoadingSpinner';

/** Old link shape; reports now live at /dashboard/reports/{id}. */
export default function LegacyReportPage() {
  const params = useParams();
  const router = useRouter();
  useEffect(() => {
    router.replace(`/dashboard/reports/${params?.reportId}`);
  }, [params, router]);
  return <LoadingSpinner />;
}
