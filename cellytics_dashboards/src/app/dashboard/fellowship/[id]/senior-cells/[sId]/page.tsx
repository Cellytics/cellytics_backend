'use client';

import { useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { LoadingSpinner } from '@/components/LoadingSpinner';

/** Old link shape; senior cells now have one page for leaders and pastors alike. */
export default function LegacySeniorCellPage() {
  const params = useParams();
  const router = useRouter();
  useEffect(() => {
    router.replace(`/dashboard/senior-cell/${params?.sId}`);
  }, [params, router]);
  return <LoadingSpinner />;
}
