/**
 * Mirrors the backend's weak-PIN rule (auth.is_weak_pin) so users get instant
 * feedback. The backend remains the authority.
 */
export function isWeakPin(pin: string): boolean {
  if (!/^\d{6}$/.test(pin)) return true;
  if (new Set(pin).size === 1) return true; // 000000, 111111
  const digits = pin.split('').map(Number);
  const steps = new Set(digits.slice(1).map((d, i) => d - digits[i]));
  if (steps.size === 1 && (steps.has(1) || steps.has(-1))) return true; // 123456, 654321
  if (pin.slice(0, 3) === pin.slice(3) || pin.slice(0, 2).repeat(3) === pin) return true; // 123123, 121212
  return false;
}
