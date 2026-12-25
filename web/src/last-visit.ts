/** Away for longer than this, coming back is another visit: loading the page again or going to another tab for a moment is not. */
const away = 30 * 60_000;
type Store = Pick<Storage, 'getItem' | 'setItem'>;

/** Says that this account is here now, and returns when its visit before this one ended: nothing in the first one, or without a store that answers.
 * What the browser keeps is two dates, `seen` (the last time it was here) and `before` (when the visit before ended). */
export function previousVisit(actorId: string, now = Date.now(), store: () => Store | undefined = () => localStorage): number | undefined {
  try {
    const kept = store()!; const key = `kairos:visit:${actorId}`; let { seen, before } = read(kept.getItem(key), now);
    if (seen !== undefined && now - seen > away) before = seen;
    kept.setItem(key, JSON.stringify({ seen: now, before })); return before;
  } catch { return undefined; } // the browser blocks the store, or it is full
}

/** Two dates that have passed, or nothing: anybody can write in the store of the browser. */
function read(value: string | null, now: number): { seen?: number; before?: number } {
  const past = (date: unknown) => typeof date === 'number' && date > 0 && date <= now + 60_000 ? date : undefined; let kept: Record<string, unknown>;
  try { kept = { ...JSON.parse(value ?? '{}') }; } catch { return {}; }
  const seen = past(kept.seen); return seen === undefined ? {} : { seen, before: past(kept.before) };
}
