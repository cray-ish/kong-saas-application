import type { BookingStatus } from "../../api/types";

export function StatusBadge({ status }: { status: BookingStatus }) {
  return <span className={`badge badge--${status.toLowerCase()}`}>{status.toLowerCase()}</span>;
}
