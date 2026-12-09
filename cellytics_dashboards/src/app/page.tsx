import Link from 'next/link';

function Choice({ href, title, body }: { href: string; title: string; body: string }) {
  return (
    <Link href={href}
      className="group flex items-center justify-between gap-4 rounded-lg border border-gray-200 bg-white px-5 py-4 hover:border-navy">
      <span>
        <span className="block font-medium text-navy">{title}</span>
        <span className="mt-0.5 block text-sm text-slate-500">{body}</span>
      </span>
      <svg viewBox="0 0 20 20" className="h-5 w-5 shrink-0 text-slate-400 group-hover:text-navy" fill="none"
        stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d="M8 5l5 5-5 5" />
      </svg>
    </Link>
  );
}

export default function Home() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-md">
        <h1 className="font-serif text-3xl text-navy">Cellytics</h1>
        <p className="mt-2 text-slate-600">Weekly cell reports for the zone. How do you want to sign in?</p>
        <div className="mt-8 space-y-3">
          <Choice href="/app/login" title="I lead a cell" body="Send this week's report from your phone" />
          <Choice href="/login" title="Pastors and administrators" body="Senior cell, fellowship and zone dashboards" />
        </div>
      </div>
    </main>
  );
}
