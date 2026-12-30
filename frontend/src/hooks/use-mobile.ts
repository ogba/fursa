import { useSyncExternalStore } from "react";

const PHONE_WIDTH = 768;

/** True when the window is narrower than the given width. */
export function useIsMobile(width = PHONE_WIDTH) {
  return useSyncExternalStore(
    (onChange) => {
      addEventListener("resize", onChange);
      return () => removeEventListener("resize", onChange);
    },
    () => innerWidth < width,
  );
}
