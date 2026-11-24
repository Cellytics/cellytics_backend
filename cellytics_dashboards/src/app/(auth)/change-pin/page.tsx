'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { useAuth } from '@/context/AuthContext';
import { isWeakPin } from '@/utils/pin';

const pinInputClass =
  'w-full rounded-lg border border-gray-300 px-4 py-2 tracking-[0.4em] outline-none focus:border-transparent focus:ring-2 focus:ring-gold disabled:bg-gray-100';

export default function ChangePinPage() {
  const { user, isLoading, isAuthenticated, mustChangePin, changePin, logout } = useAuth();
  const router = useRouter();
  const [currentPin, setCurrentPin] = useState('');
  const [newPin, setNewPin] = useState('');
  const [confirmPin, setConfirmPin] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) router.replace('/login');
  }, [isLoading, isAuthenticated, router]);

  const digits = (value: string) => value.replace(/\D/g, '').slice(0, 6);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!/^\d{6}$/.test(currentPin) || !/^\d{6}$/.test(newPin)) {
      setError('PINs must be exactly 6 digits.');
      return;
    }
    if (newPin !== confirmPin) {
      setError('The new PINs do not match.');
      return;
    }
    if (newPin === currentPin) {
      setError('Choose a PIN that is different from your current one.');
      return;
    }
    if (isWeakPin(newPin)) {
      setError('That PIN is too easy to guess. Avoid repeated or sequential digits.');
      return;
    }

    setSaving(true);
    try {
      await changePin(currentPin, newPin);
      router.replace('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not change PIN.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="w-full max-w-sm">
      <div className="mb-8">
        <h2 className="mb-2 text-3xl font-bold text-navy">
          {mustChangePin ? 'Choose your PIN' : 'Change PIN'}
        </h2>
        <p className="text-gray-600">
          {mustChangePin
            ? `Welcome${user ? `, ${user.name}` : ''}. You signed in with a one-time PIN. Choose a personal 6-digit PIN to continue.`
            : 'Enter your current PIN and choose a new one.'}
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

        <div>
          <label htmlFor="current" className="mb-1 block text-sm font-medium text-gray-700">
            {mustChangePin ? 'One-time PIN' : 'Current PIN'}
          </label>
          <input id="current" type="password" inputMode="numeric" autoComplete="current-password"
            value={currentPin} onChange={(e) => setCurrentPin(digits(e.target.value))}
            disabled={saving} className={pinInputClass} />
        </div>
        <div>
          <label htmlFor="new" className="mb-1 block text-sm font-medium text-gray-700">New PIN</label>
          <input id="new" type="password" inputMode="numeric" autoComplete="new-password"
            value={newPin} onChange={(e) => setNewPin(digits(e.target.value))}
            disabled={saving} className={pinInputClass} />
          <p className="mt-1 text-xs text-gray-500">6 digits. Avoid 123456, 111111 and similar.</p>
        </div>
        <div>
          <label htmlFor="confirm" className="mb-1 block text-sm font-medium text-gray-700">Confirm new PIN</label>
          <input id="confirm" type="password" inputMode="numeric" autoComplete="new-password"
            value={confirmPin} onChange={(e) => setConfirmPin(digits(e.target.value))}
            disabled={saving} className={pinInputClass} />
        </div>

        <Button type="submit" fullWidth loading={saving} disabled={saving}>
          Save PIN
        </Button>
        <button type="button" onClick={() => { logout(); router.replace('/login'); }}
          className="w-full text-center text-sm text-gray-600 hover:text-navy">
          Sign out
        </button>
      </form>
    </div>
  );
}
