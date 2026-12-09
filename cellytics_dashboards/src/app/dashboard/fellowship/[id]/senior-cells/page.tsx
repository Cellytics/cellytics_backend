'use client';

import { useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { LoadingSpinner } from '@/components/LoadingSpinner';

/** Senior cells are listed, and added, on the fellowship dashboard itself. */
export default function LegacySeniorCellsPage() {
  const params = useParams();
  const router = useRouter();
  useEffect(() => {
    router.replace(`/dashboard/fellowship/${params?.id}`);
  }, [params, router]);
  return <LoadingSpinner />;
}
