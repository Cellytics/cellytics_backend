/**
 * LOGIN PAGE
 * 
 * The login page.
 * Uses LoginForm component for the actual form.
 * 
 * Routes:
 *   GET /login
 *   POST /login (handled in AuthContext)
 */

'use client';

import { useAuth } from '@/context/AuthContext';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { LoginForm } from '@/components/LoginForm';

export default function LoginPage() {
  const { isAuthenticated, isLoading, mustChangePin, error } = useAuth();
  const router = useRouter();

  // If already logged in, continue to the dashboard (or the PIN change step)
  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      router.replace(mustChangePin ? '/change-pin' : '/dashboard');
    }
  }, [isAuthenticated, isLoading, mustChangePin, router]);

  return (
    <div className="w-full max-w-sm">
      <div className="mb-8">
        <h2 className="text-3xl font-bold text-navy mb-2">Sign In</h2>
        <p className="text-gray-600">
          Access your Cellytics dashboard with your credentials.
        </p>
      </div>

      {error && !isAuthenticated && (
        <p className="mb-4 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">{error}</p>
      )}
      <LoginForm />
    </div>
  );
}
