'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/context/AuthContext';
import { Shell, type NavGroup, type NavItem } from '@/components/Sidebar';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import type { User } from '@/types/auth';

function navFor(user: User | null): NavGroup[] {
  if (!user) return [];
  const reports: NavItem = { href: '/dashboard/reports', label: 'Reports', icon: 'reports' };

  switch (user.role) {
    case 'system_admin':
      return [
        { title: 'Monitor', items: [{ href: '/dashboard/admin', label: 'System', icon: 'system', exact: true }] },
        {
          title: 'Manage',
          items: [
            { href: '/dashboard/admin/structure', label: 'Structure', icon: 'structure' },
            { href: '/dashboard/zone/users', label: 'People', icon: 'users' },
            reports,
          ],
        },
        {
          title: 'Zone view',
          items: [
            { href: '/dashboard/zone', label: 'Zone overview', icon: 'overview', exact: true },
            { href: '/dashboard/zone/fellowships', label: 'Fellowships', icon: 'fellowships' },
          ],
        },
      ];
    case 'zonal_admin':
    case 'zonal_pastor': {
      const items: NavItem[] = [
        { href: '/dashboard/zone', label: 'Zone overview', icon: 'overview', exact: true },
        { href: '/dashboard/zone/fellowships', label: 'Fellowships', icon: 'fellowships' },
        reports,
      ];
      if (user.role === 'zonal_admin') items.push({ href: '/dashboard/zone/users', label: 'People', icon: 'users' });
      return [{ items }];
    }
    case 'fellowship_pastor':
      if (!user.fellowship_id) return [{ items: [reports] }];
      return [{
        items: [
          { href: `/dashboard/fellowship/${user.fellowship_id}`, label: 'Fellowship', icon: 'overview', exact: true },
          { href: `/dashboard/fellowship/${user.fellowship_id}/cells`, label: 'Cells', icon: 'cells' },
          reports,
        ],
      }];
    case 'senior_cell_leader':
      if (!user.senior_cell_id) return [{ items: [reports] }];
      return [{
        items: [
          { href: `/dashboard/senior-cell/${user.senior_cell_id}`, label: 'Senior cell', icon: 'seniorCell', exact: true },
          reports,
        ],
      }];
    default:
      return [];
  }
}

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading, mustChangePin, user } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) router.replace('/login');
    else if (mustChangePin) router.replace('/change-pin');
  }, [isAuthenticated, isLoading, mustChangePin, router]);

  if (isLoading) return <LoadingSpinner />;
  if (!isAuthenticated || mustChangePin) return null;

  return <Shell nav={navFor(user)}>{children}</Shell>;
}
