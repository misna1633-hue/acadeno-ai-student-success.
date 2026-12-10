import { createContext, useContext, useState } from "react";
import { api, session } from "./api";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(session.user());

  const login = async (email, password, portal) => {
    const res = await api.post("/auth/login", { email, password, portal });
    session.save(res.token, res.user);
    setUser(res.user);
    return res.user;
  };
  const completeSetup = async (form) => {
    const res = await api.post("/auth/setup", form);
    session.save(res.token, res.user);
    setUser(res.user);
    return res.user;
  };
  const update = (u) => { session.setUser(u); setUser(u); };
  const logout = () => { session.clear(); setUser(null); };

  return <AuthContext.Provider value={{ user, login, completeSetup, update, logout }}>{children}</AuthContext.Provider>;
}
