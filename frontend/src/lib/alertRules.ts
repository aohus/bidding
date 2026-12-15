import type { AlertRuleKey, AlertRules } from '@/types/alert';

export const EMPTY_ALERT_RULES: AlertRules = {
  jntcontrctAllowedRgns: [],
  mainCnstyInclude: [],
  mainCnstyExclude: [],
  industryInclude: [],
  excludeDocKeywords: [],
};

export interface AlertRuleField {
  key: AlertRuleKey;
  label: string;
  placeholder: string;
  help: string;
}

/** 규칙 입력 UI 설명. 매칭은 모두 부분일치. */
export const ALERT_RULE_FIELDS: AlertRuleField[] = [
  {
    key: 'jntcontrctAllowedRgns',
    label: '지역의무공동도급 허용 지역',
    placeholder: '예: 경기',
    help: '지역의무공동도급 공고는 의무지역이 이 지역일 때만 알림 (해당 없는 공고는 통과)',
  },
  {
    key: 'mainCnstyInclude',
    label: '주공종 포함',
    placeholder: '예: 조경식재ㆍ시설물공사업',
    help: '주공종(업종명)이 이 중 하나이거나, 아래 업종 포함에 맞으면 알림. 식재/시설물 구분은 검색 조건의 주력분야로',
  },
  {
    key: 'industryInclude',
    label: '업종 포함 (면허제한)',
    placeholder: '예: 조경',
    help: '면허제한 업종에 이 단어가 있으면 주공종과 관계없이 알림',
  },
  {
    key: 'mainCnstyExclude',
    label: '주공종 제외',
    placeholder: '예: 토목공사업',
    help: '주공종(업종명)이 이 중 하나면 제외 (포함 규칙보다 우선)',
  },
  {
    key: 'excludeDocKeywords',
    label: '공고문 본문 제외 키워드',
    placeholder: '예: 사전조사, 실태조사',
    help: '입찰공고문 파일 본문에 있으면 제외. 공고문을 확인하지 못하면 "미확인"으로 알림',
  },
];

const RULE_KEYS = Object.keys(EMPTY_ALERT_RULES) as AlertRuleKey[];

function cleanList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const trimmed = value
    .filter((v): v is string => typeof v === 'string')
    .map((v) => v.trim())
    .filter(Boolean);
  return Array.from(new Set(trimmed));
}

/** 서버/사용자 입력을 AlertRules 모양으로 정규화한다 (알 수 없는 키 제거). */
export function normalizeAlertRules(raw: Partial<AlertRules> | null | undefined): AlertRules {
  const source = (raw ?? {}) as Record<string, unknown>;
  return RULE_KEYS.reduce(
    (acc, key) => ({ ...acc, [key]: cleanList(source[key]) }),
    { ...EMPTY_ALERT_RULES },
  );
}

export function countActiveRules(rules: AlertRules): number {
  return RULE_KEYS.filter((key) => rules[key].length > 0).length;
}
