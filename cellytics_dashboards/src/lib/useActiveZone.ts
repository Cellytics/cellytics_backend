'use client';

/**
 * The zone the zone pages should show.
 *
 * Zonal admins and pastors always see their own zone. System admins have no
 * zone of their own, so they pick one; the choice is remembered per browser.
 */

import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/context/AuthContext';
import { ACTIVE_ZONE_KEY } from '@/utils/constants';

export interface ZoneOption {
  id: string;
  name: string;
}

const ZONE_CHANGED = 'cellytics:zone-changed';

export function useActiveZone() {
  const { user } = useAuth();
  const isSystemAdmin = user?.role === 'system_admin';
  const [zones, setZones] = useState<ZoneOption[]>([]);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    if (!isSystemAdmin) return;
    try {
      setSelected(localStorage.getItem(ACTIVE_ZONE_KEY));
    } catch {
      /* storage unavailable */
    }
    apiClient
      .get<ZoneOption[]>('/api/admin/zones')
      .then(({ data }) => {
        setZones(data);
        setSelected((current) => current && data.some((z) => z.id === current) ? current : data[0]?.id ?? null);
      })
      .catch(() => setZones([]));

    const onChange = (e: Event) => setSelected((e as CustomEvent<string>).detail);
    window.addEventListener(ZONE_CHANGED, onChange);
    return () => window.removeEventListener(ZONE_CHANGED, onChange);
  }, [isSystemAdmin]);

  const setZoneId = useCallback((id: string) => {
    try {
      localStorage.setItem(ACTIVE_ZONE_KEY, id);
    } catch {
      /* storage unavailable */
    }
    window.dispatchEvent(new CustomEvent(ZONE_CHANGED, { detail: id }));
  }, []);

  return {
    zoneId: isSystemAdmin ? selected : user?.zone_id ?? null,
    zones,
    canSwitch: isSystemAdmin,
    setZoneId,
  };
}
