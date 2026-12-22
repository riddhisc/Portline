import { STATUS_COLOR } from "@/lib/domain";
import type { Status } from "@/lib/types";

export function StatusPill({ status }: { status: Status }) {
  const c = STATUS_COLOR[status];
  return (
    <span
      className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-[3px] text-[12.5px] font-semibold"
      style={{ background: `color-mix(in srgb, ${c} 16%, transparent)` }}
    >
      <i className="h-2 w-2 rounded-full" style={{ background: c }} />
      {status}
    </span>
  );
}
