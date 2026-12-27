export interface BusinessProfileSettings {
  business_name: string;
  legal_name: string;
  contact_email: string;
  support_phone: string;
}

export interface RegionalSettings {
  currency: string;
  locale: string;
  timezone: string;
  date_format: string;
  fiscal_year_start: string;
}

export interface DashboardSettings {
  default_date_range: string;
  default_order_status: string;
  rows_per_page: number;
  compact_numbers: boolean;
  show_data_notes: boolean;
}

export interface NotificationSettings {
  data_quality_alerts: boolean;
  report_ready: boolean;
  weekly_summary: boolean;
  import_summary: boolean;
}

export interface WorkspaceSettings {
  business_profile: BusinessProfileSettings;
  regional: RegionalSettings;
  dashboard: DashboardSettings;
  notifications: NotificationSettings;
}

export interface SettingsData {
  settings: WorkspaceSettings;
  updated_at: string | null;
  data_management: {
    database: string;
    record_counts: Record<string, number>;
    supported_import_formats: string[];
    backup_available: boolean;
    backup_method?: string;
    legacy_json_export_available?: boolean;
    reset_available: boolean;
    note: string;
  };
  account_security: {
    available: boolean;
    cookie_secure?: boolean;
    session_cookie?: string;
    message: string;
  };
  authentication?: {
    enabled: boolean;
    message: string;
  };
}
