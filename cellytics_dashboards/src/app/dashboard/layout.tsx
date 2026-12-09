'use client';

import { useAuth } from '@/context/AuthContext';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { Sidebar } from '@/components/Sidebar';
import { LoadingSpinner } from '@/components/LoadingSpinner';

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isAuthenticated, isLoading, mustChangePin, user } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) router.replace('/login');
    else if (mustChangePin) router.replace('/change-pin');
  }, [isAuthenticated, isLoading, mustChangePin, router]);

  if (isLoading) {
    return <LoadingSpinner />;
  }

  if (!isAuthenticated || mustChangePin) {
    return null;
  }

  const isZoneUser = user?.role === 'zonal_admin' || user?.role === 'zonal_pastor' || user?.role === 'system_admin';
  const canManageUsers = user?.role === 'zonal_admin' || user?.role === 'system_admin';

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar>
        {user?.role === 'fellowship_pastor' && user.fellowship_id && (
          <>
            <Sidebar.Item href={`/dashboard/fellowship/${user.fellowship_id}`} icon="FP">
              Fellowship
            </Sidebar.Item>
            <Sidebar.Item href={`/dashboard/fellowship/${user.fellowship_id}/cells`} icon="C">
              Cells
            </Sidebar.Item>
            <Sidebar.Item href="/dashboard/reports" icon="R">
              Reports
            </Sidebar.Item>
          </>
        )}

        {user?.role === 'senior_cell_leader' && user.senior_cell_id && (
          <>
            <Sidebar.Item href={`/dashboard/senior-cell/${user.senior_cell_id}`} icon="SC">
              My senior cell
            </Sidebar.Item>
            <Sidebar.Item href="/dashboard/reports" icon="R">
              Reports
            </Sidebar.Item>
          </>
        )}

        {isZoneUser && (
          <>
            <Sidebar.Item href="/dashboard/zone" icon="Z">
              Zone Overview
            </Sidebar.Item>
            <Sidebar.Item href="/dashboard/zone/fellowships" icon="F">
              Fellowships
            </Sidebar.Item>
            <Sidebar.Item href="/dashboard/reports" icon="R">
              Reports
            </Sidebar.Item>
            {canManageUsers && (
              <Sidebar.Item href="/dashboard/zone/users" icon="U">
                Users
              </Sidebar.Item>
            )}
          </>
        )}

        <div className="my-4 border-t border-navy/30" />
      </Sidebar>

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">{children}</div>
    </div>
  );
}
