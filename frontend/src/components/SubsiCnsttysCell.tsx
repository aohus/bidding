import type { SubsiCnsttyInfo } from '@/types/bid';

interface SubsiCnsttysCellProps {
  subsiCnsttys: SubsiCnsttyInfo[] | null | undefined;
  /** 검색한 부공종 — 이 업종이 들어간 줄을 강조한다. */
  terms: string[];
}

const isHit = (nm: string, terms: string[]): boolean => terms.some((t) => nm === t || nm.includes(t));

/** 결과 표 부공종 열: 공고에 섞인 다른 공종과 업종평가비율. */
export function SubsiCnsttysCell({ subsiCnsttys, terms }: SubsiCnsttysCellProps) {
  if (!subsiCnsttys || subsiCnsttys.length === 0) return <span className="text-muted-foreground">-</span>;
  return (
    <ul className="min-w-0 space-y-0.5">
      {subsiCnsttys.map((s, i) => {
        const hit = isHit(s.nm, terms);
        return (
          <li
            key={`${s.nm}-${i}`}
            aria-current={hit ? 'true' : undefined}
            className={`truncate ${hit ? 'font-medium text-orange-700' : ''}`}
            title={s.evlRt ? `${s.nm} (업종평가비율 ${s.evlRt}%)` : s.nm}
          >
            {s.nm}
            {s.evlRt && <span className="text-xs text-muted-foreground"> {s.evlRt}%</span>}
          </li>
        );
      })}
    </ul>
  );
}
