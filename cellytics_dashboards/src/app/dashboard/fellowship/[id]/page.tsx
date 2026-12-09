'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { Button } from '@/components/Button';
import { Overview } from '@/components/Overview';
import { Page } from '@/components/Page';
import { StructureBuilder } from '@/components/StructureBuilder';
import { useAuth } from '@/context/AuthContext';
import { apiClient } from '@/lib/api';
import type { FellowshipResponse } from '@/types/zone';

export default function FellowshipDashboardPage() {
  const params = useParams();
  const fellowshipId = params?.id as string;
  const { user } = useAuth();
  const [fellowship, setFellowship] = useState<FellowshipResponse | null>(null);
  const [adding, setAdding] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!fellowshipId) return;
    apiClient
      .get<FellowshipResponse>(`/api/admin/fellowships/${fellowshipId}`)
      .then(({ data }) => setFellowship(data))
      .catch(() => setFellowship(null));
  }, [fellowshipId]);

  const isOwnFellowship = user?.role === 'fellowship_pastor';

  return (
    <Page
      eyebrow={isOwnFellowship ? `Welcome, ${user?.name}` : 'Fellowship'}
      title={fellowship?.name ?? user?.fellowship_name ?? 'Fellowship'}
      subtitle={[fellowship?.location, fellowship?.pastor_name && `Pastor ${fellowship.pastor_name}`]
        .filter(Boolean)
        .join(' · ')}
      actions={
        <>
          <Link href={`/dashboard/fellowship/${fellowshipId}/cells`}>
            <Button variant="secondary">All cells</Button>
          </Link>
          {!adding && <Button onClick={() => setAdding(true)}>Add senior cells</Button>}
        </>
      }
    >
      {adding && (
        <section className="mb-6 rounded-lg border border-gray-200 bg-white p-5">
          <h2 className="mb-1 font-serif text-lg text-navy">Add senior cells and their cells</h2>
          <p className="mb-4 text-sm text-slate-500">
            Use + to add as many as you need. Each leader gets a login when you save.
          </p>
          <StructureBuilder
            fellowshipId={fellowshipId}
            onCreated={() => setVersion((v) => v + 1)}
            onCancel={() => setAdding(false)}
          />
        </section>
      )}

      <Overview
        key={version}
        scope="fellowship"
        id={fellowshipId}
        hrefFor={(row) => `/dashboard/senior-cell/${row.id}`}
        reviewHref={`/dashboard/reports?fellowship_id=${fellowshipId}`}
      />
    </Page>
  );
}
