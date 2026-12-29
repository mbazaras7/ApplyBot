import type { RunDetail } from '@/hooks/runs'

/** A run's status in words, for badges in the run panel and the history. */
export const STATUS_LABELS: Record<RunDetail['status'], string> = {
  queued: 'Waiting to start',
  running: 'Working',
  awaiting_review: 'Ready for review',
  completed: 'Done',
  compile_failed: "Approved, but the PDF didn't compile",
  failed: 'Failed',
  below_fit: 'Below your fit threshold',
  dismissed: 'Dismissed',
}
