/**
 * DASHBOARD INDEX — sends each role to its dashboard.
 *
 *   zonal_admin / zonal_pastor / system_admin -> /dashboard/zone
 *   fellowship_pastor                         -> /dashboard/fellowship/{id}
 *   senior_cell_leader                        -> /dashboard/senior-cell/{id}
 *   cell_leader                               -> /app (the light web app)
 */

'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/context/AuthContext';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { Button } from '@/components/Button';
import { ZONE_ROLES } from '@/utils/constants';

export default function DashboardPage() {
  const { user, isLoading, logout } = useAuth();
  const router = useRouter();

  const target = (() => {
    if (!user) return null;
    if ((ZONE_ROLES as readonly string[]).includes(user.role)) return '/dashboard/zone';
    if (user.role === 'fellowship_pastor' && user.fellowship_id) {
      return `/dashboard/fellowship/${user.fellowship_id}`;
    }
    if (user.role === 'senior_cell_leader' && user.senior_cell_id) {
      return `/dashboard/senior-cell/${user.senior_cell_id}`;
    }
    if (user.role === 'cell_leader') return '/app';
    return null;
  })();

  useEffect(() => {
    if (!isLoading && target) router.replace(target);
  }, [isLoading, target, router]);

  if (isLoading || target) return <LoadingSpinner />;

  return (
    <div className="flex h-screen items-center justify-center p-6">
      <div className="max-w-md rounded-lg border border-gray-200 bg-white p-8 text-center shadow-sm">
        <h1 className="text-xl font-semibold text-navy">Nothing to show yet</h1>
        <p className="mt-3 text-slate-600">
          Your account is not linked to a cell, fellowship or zone yet. Ask your administrator to link it.
        </p>
        <Button className="mt-6" variant="secondary" onClick={() => { logout(); router.replace('/login'); }}>
          Sign out
        </Button>
      </div>
    </div>
  );
}
