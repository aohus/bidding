/** 저장검색별 신규공고 알림 개인 규칙 (backend app/schemas/alert.py AlertRules). */
export interface AlertRules {
  jntcontrctAllowedRgns: string[];
  mainCnstyInclude: string[];
  mainCnstyExclude: string[];
  industryInclude: string[];
  excludeDocKeywords: string[];
}

export type AlertRuleKey = keyof AlertRules;

export interface SavedSearch {
  search_id: string;
  user_id: string;
  search_name: string;
  filters: Record<string, unknown>;
  created_at: string;
  alert_enabled: boolean;
  alert_enabled_at: string | null;
  alert_rules: Partial<AlertRules>;
}

export interface SavedSearchAlertUpdate {
  alert_enabled?: boolean;
  alert_rules?: AlertRules;
}

export interface ApiKey {
  key_id: string;
  name: string;
  key_prefix: string;
  created_at: string | null;
  last_used_at: string | null;
}

/** 발급 직후 1회만 평문 key 가 포함된다. */
export interface ApiKeyCreated extends ApiKey {
  key: string;
}
