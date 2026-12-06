import { create } from "zustand";
import { apiRequest } from "./api";

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: string;
  permissions: {
    modules: string[];
    can_write: boolean;
    can_manage_users?: boolean;
    can_train_models?: boolean;
    can_reset_demo?: boolean;
  };
  department?: string | null;
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
}

interface AuthState {
  user: AuthUser | null;
  token: string | null;
  isHydrated: boolean;
  setSession: (token: string, user: AuthUser) => void;
  clearSession: () => void;
  hydrate: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  token: null,
  isHydrated: false,
  setSession: (token, user) => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("supplymind_token", token);
      window.localStorage.setItem("supplymind_user", JSON.stringify(user));
    }
    set({ token, user, isHydrated: true });
  },
  clearSession: () => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("supplymind_token");
      window.localStorage.removeItem("supplymind_user");
    }
    set({ token: null, user: null, isHydrated: true });
  },
  hydrate: async () => {
    if (typeof window === "undefined") {
      set({ isHydrated: true });
      return;
    }
    const token = window.localStorage.getItem("supplymind_token");
    if (!token) {
      set({ token: null, user: null, isHydrated: true });
      return;
    }
    try {
      const me = await apiRequest<AuthUser>("/auth/me");
      window.localStorage.setItem("supplymind_user", JSON.stringify(me));
      set({ token, user: me, isHydrated: true });
    } catch {
      window.localStorage.removeItem("supplymind_token");
      window.localStorage.removeItem("supplymind_user");
      set({ token: null, user: null, isHydrated: true });
    }
  },
}));
