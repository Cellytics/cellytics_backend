/* eslint-disable @next/next/no-img-element */

/** The branded frame around the leader app's sign-in and PIN screens. */
export function AuthFrame({ title, intro, children }: { title: string; intro: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex min-h-[100dvh] flex-col bg-[#F6F5F1]">
      <header
        className="bg-navy px-6 pb-10 text-white"
        style={{ paddingTop: 'max(env(safe-area-inset-top), 2.5rem)' }}
      >
        <div className="mx-auto max-w-md">
          <div className="flex items-center gap-3">
            <img src="/icons/icon-192.png" alt="" className="h-11 w-11 rounded-xl" />
            <div>
              <p className="font-serif text-lg font-bold tracking-[0.18em]">CELLYTICS</p>
              <p className="text-xs tracking-wide text-gold">Cell leader</p>
            </div>
          </div>
          <h1 className="mt-8 font-serif text-3xl">{title}</h1>
          <div className="mt-2 text-sm leading-relaxed text-white/70">{intro}</div>
        </div>
      </header>
      <main
        className="mx-auto -mt-5 w-full max-w-md flex-1 rounded-t-3xl bg-[#F6F5F1] px-6 pt-7"
        style={{ paddingBottom: 'max(env(safe-area-inset-bottom), 1.5rem)' }}
      >
        {children}
      </main>
    </div>
  );
}
