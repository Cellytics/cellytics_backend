'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { PinChangeForm } from '@/components/PinChangeForm';
import { useAuth } from '@/context/AuthContext';

export default function ChangePinPage() {
  const { user, isLoading, isAuthenticated, mustChangePin, logout } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) router.replace('/login');
    // Cell leaders choose their PIN inside the leader app.
    else if (user?.role === 'cell_leader') router.replace('/app/pin');
  }, [isLoading, isAuthenticated, user, router]);

  return (
    <div className="w-full max-w-sm">
      <div className="mb-6">
        <h1 className="font-serif text-3xl text-navy">
          {mustChangePin ? 'Choose your PIN' : 'Change PIN'}
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          {mustChangePin
            ? `Welcome${user ? `, ${user.name}` : ''}. You signed in with a one-time PIN. Choose a personal 6-digit PIN to continue.`
            : 'Enter your current PIN and choose a new one.'}
        </p>
      </div>
      <PinChangeForm
        variant="dashboard"
        onDone={() => router.replace('/dashboard')}
        onSignOut={() => {
          logout();
          router.replace('/login');
        }}
      />
    </div>
  );
}
