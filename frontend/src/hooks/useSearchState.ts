import { useState, useEffect, useRef } from 'react';
import { BidSearchParams, BidItem } from '@/types/bid';

export const SEARCH_PARAMS_KEY = 'searchParams';

const STORAGE_KEYS = {
  SEARCH_PARAMS: SEARCH_PARAMS_KEY,
  SEARCH_RESULTS: 'searchResults',
  TOTAL_COUNT: 'totalCount',
  PAGE: 'page'
};

type ParamsStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

/** 재진입 시 폼과 결과를 되살릴 마지막 검색 조건. 없거나 깨졌으면 null. */
export function readStoredSearchParams(storage: ParamsStorage = localStorage): BidSearchParams | null {
  const raw = storage.getItem(SEARCH_PARAMS_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as BidSearchParams;
  } catch {
    return null;
  }
}

/**
 * 기본값을 새로 저장하면 마지막 검색 조건을 잊는다. 다음 진입 때 예전 검색 조건이 아니라
 * 방금 저장한 기본 조건으로 폼을 채우고 검색하게 한다. 지금 화면의 상태(페이지 이동 등)는 그대로 둔다.
 */
export function forgetStoredSearchParams(storage: ParamsStorage = localStorage): void {
  storage.removeItem(SEARCH_PARAMS_KEY);
}

/**
 * 검색 조건을 저장한다. 같은 조건 객체로 다시 검색(페이지·정렬·행 수 변경)할 때는 쓰지 않는다 —
 * 기본값 저장으로 잊은 예전 조건이 페이지 이동만으로 되살아나지 않게 한다.
 */
export function persistSearchParams(
  storage: ParamsStorage,
  previous: BidSearchParams | null,
  next: BidSearchParams | null,
): void {
  if (next === previous) return;
  if (next) storage.setItem(SEARCH_PARAMS_KEY, JSON.stringify(next));
  else storage.removeItem(SEARCH_PARAMS_KEY);
}

export function useSearchState() {
  const [searchParams, setSearchParamsState] = useState<BidSearchParams | null>(null);
  const [bids, setBidsState] = useState<BidItem[]>([]);
  const [totalCount, setTotalCountState] = useState(0);
  const [currentPage, setCurrentPageState] = useState(1);
  const [isLoaded, setIsLoaded] = useState(false);
  const paramsRef = useRef<BidSearchParams | null>(null);

  // Initialize from localStorage
  useEffect(() => {
    try {
      const storedParams = readStoredSearchParams();
      const storedResults = localStorage.getItem(STORAGE_KEYS.SEARCH_RESULTS);
      const storedTotal = localStorage.getItem(STORAGE_KEYS.TOTAL_COUNT);
      const storedPage = localStorage.getItem(STORAGE_KEYS.PAGE);

      if (storedParams) {
        paramsRef.current = storedParams;
        setSearchParamsState(storedParams);
      }
      if (storedResults) setBidsState(JSON.parse(storedResults));
      if (storedTotal) setTotalCountState(parseInt(storedTotal, 10));
      if (storedPage) setCurrentPageState(parseInt(storedPage, 10));
    } catch (e) {
      console.error('Failed to load search state from localStorage', e);
    } finally {
      setIsLoaded(true);
    }
  }, []);

  const setSearchParams = (params: BidSearchParams | null) => {
    persistSearchParams(localStorage, paramsRef.current, params);
    paramsRef.current = params;
    setSearchParamsState(params);
  };

  const setBids = (items: BidItem[]) => {
    setBidsState(items);
    localStorage.setItem(STORAGE_KEYS.SEARCH_RESULTS, JSON.stringify(items));
  };

  const setTotalCount = (count: number) => {
    setTotalCountState(count);
    localStorage.setItem(STORAGE_KEYS.TOTAL_COUNT, count.toString());
  };

  const setCurrentPage = (page: number) => {
    setCurrentPageState(page);
    localStorage.setItem(STORAGE_KEYS.PAGE, page.toString());
  };

  return {
    searchParams,
    setSearchParams,
    bids,
    setBids,
    totalCount,
    setTotalCount,
    currentPage,
    setCurrentPage,
    isLoaded
  };
}
