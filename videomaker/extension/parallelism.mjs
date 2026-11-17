export const MAX_PARALLEL_TABS = 10;

export function parallelTaskCount(taskCount, limit = MAX_PARALLEL_TABS) {
  const count = Number.isFinite(taskCount) ? Math.max(0, Math.floor(taskCount)) : 0;
  const cap = Number.isFinite(limit) ? Math.max(0, Math.floor(limit)) : MAX_PARALLEL_TABS;
  return Math.min(count, cap);
}
