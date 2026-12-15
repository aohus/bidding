/** 저장된 검색 조건 값(배열 또는 쉼표 구분 문자열)을 태그 목록으로 바꾼다. 앞선 후보 우선. */
export function toTagList(...candidates: unknown[]): string[] {
  for (const value of candidates) {
    const items = Array.isArray(value)
      ? value.filter((v): v is string => typeof v === 'string')
      : typeof value === 'string'
        ? value.split(',')
        : [];
    const tags = items.map((v) => v.trim()).filter(Boolean);
    if (tags.length > 0) return tags;
  }
  return [];
}
