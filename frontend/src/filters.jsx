import { createContext, useContext, useState } from "react";

const DEFAULTS = { course: "", cohortId: "", cohortName: "", weeks: 8 };
const Ctx = createContext({ ...DEFAULTS, set: () => {}, reset: () => {}, active: false });
export const useFilters = () => useContext(Ctx);

export function FilterProvider({ children }) {
  const [f, setF] = useState(DEFAULTS);
  const active = f.course !== "" || f.cohortId !== "" || f.weeks !== DEFAULTS.weeks;
  return <Ctx.Provider value={{ ...f, active, set: (patch) => setF((s) => ({ ...s, ...patch })), reset: () => setF(DEFAULTS) }}>{children}</Ctx.Provider>;
}
