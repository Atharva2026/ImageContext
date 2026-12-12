const MIN = 60_000;
/** ISO timestamp `minutes` before the moment the app loaded. */
export const minutesAgo = (minutes: number) => new Date(Date.now() - minutes * MIN).toISOString();
