'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { AppShell } from '@/components/leader/AppShell';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { useAuth } from '@/context/AuthContext';

/** The light web app for cell leaders (iPhone users, or anyone without the Android app). */
export default function LeaderAppLayout({ children }: { children: React.ReactNode }) {
  const { user, isLoading, isAuthenticated, mustChangePin } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) router.replace('/app/login');
    else if (mustChangePin) router.replace('/app/pin');
    else if (user?.role !== 'cell_leader') router.replace('/dashboard');
  }, [isLoading, isAuthenticated, mustChangePin, user, router]);

  if (isLoading || !user || user.role !== 'cell_leader' || mustChangePin) return <LoadingSpinner />;

  return <AppShell>{children}</AppShell>;
}
