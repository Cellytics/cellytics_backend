'use client';

import { useRouter } from 'next/navigation';

/** Title bar for an inner screen of the leader app. */
export function ScreenHeader({ title, back = false, action }: { title: string; back?: boolean; action?: React.ReactNode }) {
  const router = useRouter();
  return (
    <header
      className="sticky top-0 z-10 flex items-center gap-3 bg-[#F6F5F1]/95 px-4 pb-3 backdrop-blur"
      style={{ paddingTop: 'max(env(safe-area-inset-top), 1rem)' }}
    >
      {back && (
        <button onClick={() => router.back()} aria-label="Back" className="-ml-1 p-1 text-2xl leading-none text-navy">
          ‹
        </button>
      )}
      <h1 className="flex-1 font-serif text-2xl text-navy">{title}</h1>
      {action}
    </header>
  );
}
