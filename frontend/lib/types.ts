export interface Company {
  id: string;
  code: string | null;
  name: string;
  is_default: boolean;
}

export interface Permission {
  module: string;
  action: string;
  scope: string | null;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  company_id: string | null;
  is_superadmin: boolean;
  must_change_password?: boolean;
  companies: Company[];
  permissions: Permission[];
}

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  user: User;
}

export interface OrgNode {
  id: string;
  parent_id: string | null;
  node_type: string;
  name: string;
  code: string | null;
  is_active: boolean;
  sort_order: number;
}

export interface Notification {
  id: string;
  title: string;
  body: string | null;
  module: string | null;
  entity_type: string | null;
  is_read: boolean;
  created_at: string;
}

export interface ErrorLog {
  id: string;
  module: string;
  error_type: string;
  message: string;
  traceback: string | null;
  resolved: boolean;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
}
