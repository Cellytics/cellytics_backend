'use client';

import { useEffect, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ErrorAlert } from '@/components/ErrorAlert';
import { AuthFrame } from '@/components/leader/AuthFrame';
import { ShareIcon } from '@/components/leader/icons';
import { useAuth } from '@/context/AuthContext';
import type { User } from '@/types/auth';

const inputClass =
  'w-full rounded-xl border border-gray-300 bg-white px-4 py-3.5 text-lg outline-none focus:border-navy focus:ring-2 focus:ring-gold/60 disabled:bg-gray-100';

const nextPage = (user: Pick<User, 'role' | 'must_change_pin'>) =>
  user.role !== 'cell_leader' ? '/dashboard' : user.must_change_pin ? '/app/pin' : '/app';

/** On an iPhone in Safari (not yet on the Home Screen), say how to add it. */
function useShowInstallTip() {
  const [show, setShow] = useState(false);
  useEffect(() => {
    const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
    const standalone =
      window.matchMedia('(display-mode: standalone)').matches ||
      (navigator as Navigator & { standalone?: boolean }).standalone === true;
    setShow(ios && !standalone);
  }, []);
  return show;
}

export default function LeaderLoginPage() {
  const { user, isAuthenticated, isLoading, login, error: sessionError } = useAuth();
  const router = useRouter();
  const showInstallTip = useShowInstallTip();
  const [code, setCode] = useState('');
  const [pin, setPin] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [signingIn, setSigningIn] = useState(false);

  useEffect(() => {
    if (!isLoading && isAuthenticated && user) router.replace(nextPage(user));
  }, [isLoading, isAuthenticated, user, router]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!code.trim()) {
      setError('Enter your login code.');
      return;
    }
    if (!/^\d{6}$/.test(pin)) {
      setError('Your PIN is 6 digits.');
      return;
    }
    setSigningIn(true);
    try {
      router.replace(nextPage(await login(code, pin)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign in. Please try again.');
      setSigningIn(false);
    }
  };

  return (
    <AuthFrame title="Sign in" intro="Send your weekly cell report, even with no network. It sends by itself when you are back online.">
      <form onSubmit={handleSubmit} className="space-y-4">
        {(error || (sessionError && !isAuthenticated)) && (
          <ErrorAlert message={error || sessionError || ''} onClose={() => setError(null)} />
        )}
        <div>
          <label htmlFor="code" className="mb-1 block text-sm font-medium text-gray-700">
            Login code
          </label>
          <input
            id="code"
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase().replace(/\s/g, ''))}
            placeholder="e.g. F7KQ4M"
            autoCapitalize="characters"
            autoComplete="username"
            autoCorrect="off"
            spellCheck={false}
            disabled={signingIn}
            className={`${inputClass} tracking-[0.2em] placeholder:tracking-normal`}
          />
          <p className="mt-1 text-xs text-gray-500">The code for your cell, from your pastor.</p>
        </div>
        <div>
          <label htmlFor="pin" className="mb-1 block text-sm font-medium text-gray-700">
            PIN
          </label>
          <input
            id="pin"
            type="password"
            inputMode="numeric"
            autoComplete="current-password"
            value={pin}
            onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 6))}
            placeholder="••••••"
            disabled={signingIn}
            className={`${inputClass} tracking-[0.5em] placeholder:tracking-[0.3em]`}
          />
        </div>
        <button
          type="submit"
          disabled={signingIn}
          className="w-full rounded-xl bg-navy py-3.5 text-base font-semibold text-white disabled:opacity-60"
        >
          {signingIn ? 'Signing in…' : 'Sign in'}
        </button>
      </form>

      {showInstallTip && (
        <div className="mt-6 rounded-xl border border-gold/40 bg-gold/10 px-4 py-3 text-sm text-slate-700">
          <p className="font-semibold text-navy">Keep Cellytics on your Home Screen</p>
          <p className="mt-1">It then opens like an app. In Safari:</p>
          <ol className="mt-2 list-decimal space-y-1.5 pl-5">
            <li>
              Tap Share{' '}
              <span className="inline-block align-[-5px] text-navy">
                <ShareIcon />
              </span>{' '}
              at the bottom of the screen. Can&apos;t see it? Tap the web address first. On newer iPhones, tap{' '}
              <span className="font-semibold">•••</span>, then Share.
            </li>
            <li>
              Scroll down and tap <span className="font-medium">Add to Home Screen</span>.
            </li>
          </ol>
          <p className="mt-3 border-t border-gold/30 pt-2">
            <span className="font-medium">Don&apos;t use a Private tab.</span> A report that has not been sent yet is lost when you close it.
          </p>
        </div>
      )}

      <p className="mt-8 text-center text-sm text-gray-500">
        Pastor or administrator?{' '}
        <Link href="/login" className="font-medium text-navy underline-offset-2 hover:underline">
          Open the dashboard
        </Link>
      </p>
    </AuthFrame>
  );
}
