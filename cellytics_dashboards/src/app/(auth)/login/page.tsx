'use client';

import { useAuth } from '@/context/AuthContext';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';
import Link from 'next/link';
import { LoginForm } from '@/components/LoginForm';

export default function LoginPage() {
  const { user, isAuthenticated, isLoading, mustChangePin, error } = useAuth();
  const router = useRouter();

  // If already signed in, continue: cell leaders to their app, others to the dashboard
  useEffect(() => {
    if (isLoading || !isAuthenticated) return;
    if (user?.role === 'cell_leader') router.replace(mustChangePin ? '/app/pin' : '/app');
    else router.replace(mustChangePin ? '/change-pin' : '/dashboard');
  }, [user, isAuthenticated, isLoading, mustChangePin, router]);

  return (
    <div className="w-full max-w-sm">
      <div className="mb-6">
        <h1 className="font-serif text-3xl text-navy">Sign in</h1>
        <p className="mt-2 text-sm text-slate-600">
          For pastors, senior cell leaders and administrators.
        </p>
      </div>

      {error && !isAuthenticated && (
        <p className="mb-4 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">{error}</p>
      )}
      <LoginForm />
      <p className="mt-6 text-center text-sm text-slate-600">
        Cell leader?{' '}
        <Link href="/app/login" className="font-medium text-navy underline-offset-2 hover:underline">
          Use the leader app
        </Link>
      </p>
    </div>
  );
}
