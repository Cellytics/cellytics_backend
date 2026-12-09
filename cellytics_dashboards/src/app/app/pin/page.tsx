'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { AuthFrame } from '@/components/leader/AuthFrame';
import { PinChangeForm } from '@/components/PinChangeForm';
import { useAuth } from '@/context/AuthContext';

/** Choose a personal PIN after a one-time PIN, or change it from Profile. */
export default function LeaderPinPage() {
  const { user, isLoading, isAuthenticated, mustChangePin, logout } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) router.replace('/app/login');
  }, [isLoading, isAuthenticated, router]);

  const firstName = user?.name.split(' ')[0];

  return (
    <AuthFrame
      title={mustChangePin ? 'Choose your PIN' : 'Change PIN'}
      intro={
        mustChangePin
          ? `Welcome${firstName ? `, ${firstName}` : ''}. You signed in with a one-time PIN. Choose your own 6-digit PIN to continue.`
          : 'Enter your current PIN, then choose a new one.'
      }
    >
      <PinChangeForm
        variant="leader"
        onDone={() => router.replace('/app')}
        onSignOut={() => {
          logout();
          router.replace('/app/login');
        }}
      />
      {!mustChangePin && (
        <button onClick={() => router.back()} className="mt-2 w-full py-2 text-center text-sm text-gray-500">
          Cancel
        </button>
      )}
    </AuthFrame>
  );
}
