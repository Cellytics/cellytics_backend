'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState, type ReactNode } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useActiveZone } from '@/lib/useActiveZone';

export const ROLE_LABEL: Record<string, string> = {
  system_admin: 'System administrator',
  zonal_admin: 'Zonal administrator',
  zonal_pastor: 'Zonal pastor',
  fellowship_pastor: 'Fellowship pastor',
  senior_cell_leader: 'Senior cell leader',
  cell_leader: 'Cell leader',
};

/** 20px stroke icons, drawn on a 24px grid. */
const ICONS = {
  system: 'M4 13h4l2-6 4 12 2-6h4',
  overview: 'M4 5h7v7H4zM13 5h7v4h-7zM13 11h7v8h-7zM4 14h7v5H4z',
  fellowships: 'M12 4l8 4-8 4-8-4 8-4zM4 12l8 4 8-4M4 16l8 4 8-4',
  cells: 'M5 5h5v5H5zM14 5h5v5h-5zM5 14h5v5H5zM14 14h5v5h-5z',
  reports: 'M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5',
  users: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5M16 4.5a3.5 3.5 0 010 6.5M18 14.8c1.8.7 3 2.4 3 5.2',
  seniorCell: 'M4 20V9l8-5 8 5v11M9 20v-6h6v6',
  structure: 'M12 3v5M12 8H6v4M12 8h6v4M4 12h4v4H4zM16 12h4v4h-4zM10 16h4v5h-4zM12 12v4',
} as const;

export type IconName = keyof typeof ICONS;

function Icon({ name }: { name: IconName }) {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.6"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={ICONS[name]} />
    </svg>
  );
}

export interface NavGroup {
  title?: string;
  items: NavItem[];
}

export interface NavItem {
  href: string;
  label: string;
  icon: IconName;
  /** Highlight only on an exact path match (section roots). */
  exact?: boolean;
}

function NavLink({ item, onNavigate }: { item: NavItem; onNavigate: () => void }) {
  const pathname = usePathname() ?? '';
  const active = item.exact ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`);
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? 'page' : undefined}
      className={`flex items-center gap-3 rounded-md px-3 py-2.5 text-[15px] ${
        active ? 'bg-white/10 font-medium text-white' : 'text-slate-300 hover:bg-white/5 hover:text-white'
      }`}
    >
      <span className={active ? 'text-gold' : ''}><Icon name={item.icon} /></span>
      {item.label}
    </Link>
  );
}

function Brand() {
  return <span className="font-serif text-lg tracking-wide text-white">Cellytics</span>;
}

/** App shell: fixed sidebar from `lg` up, top bar with a slide-in menu below it. */
export function Shell({ nav, children }: { nav: NavGroup[]; children: ReactNode }) {
  const { user, logout } = useAuth();
  const { zones, zoneId, canSwitch, setZoneId } = useActiveZone();
  const router = useRouter();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [open]);

  const signOut = () => {
    logout();
    router.push('/login');
  };

  const panel = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center border-b border-white/10 px-6"><Brand /></div>

      <nav className="flex-1 space-y-7 overflow-y-auto px-3 py-6" aria-label="Main">
        {nav.map((group, i) => (
          <div key={group.title ?? i}>
            {group.title && (
              <p className="mb-2 px-3 text-[11px] font-medium uppercase tracking-wider text-slate-400">{group.title}</p>
            )}
            <div className="space-y-1">
              {group.items.map((item) => <NavLink key={item.href} item={item} onNavigate={() => setOpen(false)} />)}
            </div>
          </div>
        ))}
      </nav>

      {canSwitch && zones.length > 1 && (
        <label className="mx-6 mb-5 block text-xs text-slate-400">
          Zone
          <select value={zoneId ?? ''} onChange={(e) => setZoneId(e.target.value)}
            className="mt-1 w-full rounded-md border-0 bg-white/10 px-2 py-1.5 text-sm text-white">
            {zones.map((z) => <option key={z.id} value={z.id} className="text-navy">{z.name}</option>)}
          </select>
        </label>
      )}

      {user && (
        <div className="border-t border-white/10 px-6 py-5">
          <p className="truncate text-sm font-medium text-white">{user.name}</p>
          <p className="text-xs text-slate-400">{ROLE_LABEL[user.role] ?? user.role}</p>
          <div className="mt-4 flex gap-5 text-sm">
            <Link href="/change-pin" className="text-slate-300 hover:text-white">Change PIN</Link>
            <button onClick={signOut} className="text-slate-300 hover:text-white">Sign out</button>
          </div>
        </div>
      )}
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 lg:pl-60">
      <aside className="fixed inset-y-0 left-0 hidden w-60 bg-navy lg:block">{panel}</aside>

      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 bg-navy px-4 lg:hidden">
        <button onClick={() => setOpen(true)} aria-label="Open menu" aria-expanded={open}
          className="-ml-2 rounded-md p-2 text-white hover:bg-white/10">
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
            <path d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </button>
        <Brand />
      </header>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85%] bg-navy shadow-xl">{panel}</aside>
        </div>
      )}

      <main>{children}</main>
    </div>
  );
}
