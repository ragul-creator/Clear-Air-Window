export function buildHourlySteps(startIso?: string | null, endIso?: string | null): string[] {
  if (!startIso || !endIso) return [];
  const start = Date.parse(startIso);
  const end = Date.parse(endIso);
  if (Number.isNaN(start) || Number.isNaN(end) || end < start) return [];

  const steps: string[] = [];
  const hourMs = 3600 * 1000;
  // Bounded to prevent runaway arrays even if window metadata is unexpectedly large.
  const maxSteps = 24 * 31;
  for (let t = start; t <= end && steps.length < maxSteps; t += hourMs) {
    steps.push(new Date(t).toISOString());
  }
  if (steps.length === 0 || steps[steps.length - 1] !== new Date(end).toISOString()) {
    steps.push(new Date(end).toISOString());
  }
  return steps;
}

export function formatUtc(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace('T', ' ').slice(0, 16) + ' UTC';
}

export function formatAge(ageSeconds?: number | null): string {
  if (ageSeconds === undefined || ageSeconds === null) return '—';
  if (ageSeconds < 60) return `${ageSeconds}s`;
  const mins = Math.round(ageSeconds / 60);
  if (mins < 60) return `${mins}m`;
  const hrs = (ageSeconds / 3600).toFixed(1);
  return `${hrs}h`;
}

export function formatLocalDateKey(iso: string, timeZone: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  try {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(d);
  } catch {
    return d.toISOString().slice(0, 10);
  }
}

export function formatLocalHour(iso: string, timeZone: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '00:00';
  try {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone,
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(d);
    const hh = parts.find((p) => p.type === 'hour')?.value ?? '00';
    const mm = parts.find((p) => p.type === 'minute')?.value ?? '00';
    return `${hh}:${mm}`;
  } catch {
    return d.toISOString().slice(11, 16);
  }
}

export function formatLocalDateTime(iso?: string | null, timeZone = 'Asia/Kolkata'): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  try {
    const datePart = formatLocalDateKey(iso, timeZone);
    const timePart = formatLocalHour(iso, timeZone);
    const tzLabel = timeZone === 'Asia/Kolkata' ? 'IST' : timeZone;
    return `${datePart} ${timePart} ${tzLabel}`;
  } catch {
    return formatUtc(iso);
  }
}
