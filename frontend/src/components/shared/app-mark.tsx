/** The icon of the app: the shape of the DataRobot icon. index.html has the same one for the browser tab. */
import { cn } from "@/lib/utils";

export const DATAROBOT_SHAPE =
  "M0 0h4.7v1H0zM4.7 1H7v1H4.7zM0 2h4.7v1H0zM7 3h2.4v1H7zM0 4h7v1H0zM7 5h2.4v1H7zM0 6h4.7v1H0zM4.7 7H7v1H4.7zM0 8h4.7v1H0z";

export const AppMark = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 32 32" className={cn("shrink-0", className)} aria-hidden>
    <rect width="32" height="32" rx="6" className="fill-go" />
    <path transform="translate(7.1 7.45) scale(1.9)" d={DATAROBOT_SHAPE} className="fill-ink" />
  </svg>
);
