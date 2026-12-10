import * as L from "lucide-react";

/** Safe lucide wrapper: an unknown icon name renders a plain circle instead of crashing the page. */
export function Icon({ name, size = 18, ...rest }) {
  const C = L[name] || L.Circle;
  return <C size={size} aria-hidden="true" {...rest} />;
}
