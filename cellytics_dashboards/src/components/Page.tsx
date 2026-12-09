/**
 * The frame every dashboard page sits in: a scrolling column with a plain
 * header (context line, title, optional actions).
 */

export function Page({
  eyebrow,
  title,
  subtitle,
  actions,
  children,
}: {
  eyebrow?: React.ReactNode;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="h-screen overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl px-5 py-7 sm:px-8">
        <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0">
            {eyebrow && <p className="text-sm text-slate-500">{eyebrow}</p>}
            <h1 className="mt-0.5 font-serif text-3xl text-navy">{title}</h1>
            {subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </header>
        {children}
      </div>
    </div>
  );
}
