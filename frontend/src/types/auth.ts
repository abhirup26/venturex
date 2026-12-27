export type Role = "viewer" | "analyst" | "business_manager" | "admin" | "super_admin";

export interface UserItem {
  id: number;
  username: string;
  email?: string;
  role: Role;
  is_active?: boolean;
  /**
   * Capability flags sent by the backend (/auth/login, /auth/me). When present
   * they are the authority; the local role rules are only a fallback for an
   * old session saved before the backend sent them.
   */
  permissions?: Record<string, boolean>;
  /** Restricted page prefixes mapped to the roles allowed to open them. */
  page_access?: Record<string, string[]>;
}

export interface LoginResponse {
  token: string;
  user: UserItem;
}
